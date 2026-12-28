#!/usr/bin/env python3
"""Исполнитель механических гейтов паков стандартов OntoShip.

Шаг «Механические гейты пака» скилла ship: конфиги-данные гейтов
установленных паков исполняет ядро в окружении проекта — команда как
список аргументов без shell-интерпретации, рабочий каталог — корень
проекта, код выхода сверяется с `expect_exit` манифеста. Контур: все
гейты зелёные — exit 0 со строкой на гейт и сводкой; красный гейт —
exit 1 с именем гейта, ожидаемым и полученным кодом и выводом команды;
нарушение контракта пака или usage-ошибка — именованный отказ (stderr,
exit 2, stdout пустой), как у валидатора. Паков нет — названный ноль,
exit 0. Вывод в UTF-8 независимо от локали; недоверенный текст (имена
гейтов, вывод команд) редактируется на границе вывода.

Манифесты всех паков валидируются до исполнения гейтов: отказ не
смешивается с выводом гейтов и не оставляет побочных эффектов исполненных
команд (контракт «stdout пустой» держится и на нескольких паках).
Идиома UTF-8 и redact — общие носители валидатора бандла.

Трассировка ниже адресует документы репозитория метода ontoship-ntin;
в проект-потребитель они не ставятся — адреса живут в репозитории
метода (провенанс назван явно, комментарий не врёт).

spec: docs/plans/standards-autoship.md#Г8 — «Готово» 8: шаг
      механических гейтов пака, конфиги-данные исполняет ядро
spec: docs/plans/standards-autoship.md#Г8 — пак — доверенный
      источник команды; валидатор проверяет схему, не семантику
spec: docs/plans/post-merge-review.md#Г2 — --stage исполняет гейты одной
      фазы, время берётся из timeout_s, таймаут завершает группу
      процессов, команда получает окружение тикета и ссылок обзора
invariant: docs/plans/core-kb.md#критерии-готовности — движки метода только stdlib
target: cli-utf8 — вывод в UTF-8 независимо от локали
"""
from __future__ import annotations

import argparse
import json
import os
import signal
import subprocess
import sys
import threading
import time
from pathlib import Path

from validate_pack import (DEFAULT_STAGE, DEFAULT_TIMEOUT_S, STAGES, PackError,
                           check_manifest, force_utf8_output, redact)

# Default gate timeout when a gate does not declare timeout_s. The contract
# names the value (pack-contract.md); the timeout itself comes from the gate.
TIMEOUT_S = DEFAULT_TIMEOUT_S
GROUP_WAIT_S = 5
WAIT_SLICE_S = 0.05
REVIEW_ENV = ("ONTOSHIP_REVIEW_BASE", "ONTOSHIP_REVIEW_TIP")


def _load_manifest(pack: Path) -> dict:
    """Манифест пака один раз; нарушение контура — PackError с причиной."""
    manifest_path = pack / "manifest.json"
    if not manifest_path.is_file():
        raise PackError("манифест: manifest.json не существует")
    try:
        return json.loads(manifest_path.read_text("utf-8"))
    except (json.JSONDecodeError, UnicodeDecodeError) as e:
        raise PackError(f"манифест: не JSON ({e})") from e
    except OSError as e:
        raise PackError(f"манифест: не читается ({e})") from e


def _gate_env(stage: str) -> dict[str, str]:
    """Окружение команды из окружения исполнителя; фаза pre-merge не
    передаёт переменные ссылок обзора."""
    env = dict(os.environ)
    if stage != "post-merge":
        for key in REVIEW_ENV:
            env.pop(key, None)
    return env


def _group_exists(pgid: int) -> bool:
    try:
        os.killpg(pgid, 0)
    except ProcessLookupError:
        return False
    except PermissionError:
        return True
    return True


def _terminate_group(proc: subprocess.Popen) -> bool:
    """Завершает группу процессов гейта и ждёт её выхода; False —
    завершение не подтверждено."""
    try:
        os.killpg(proc.pid, signal.SIGKILL)
    except ProcessLookupError:
        pass
    except OSError:
        return False
    try:
        proc.wait(timeout=GROUP_WAIT_S)
    except subprocess.TimeoutExpired:
        return False
    deadline = time.monotonic() + GROUP_WAIT_S
    while _group_exists(proc.pid):
        if time.monotonic() >= deadline:
            return False
        time.sleep(0.05)
    return True


def _read_stream(stream, captured: dict[str, str], key: str) -> None:
    """Читает поток команды в фоне; ошибка чтения не теряется."""
    try:
        captured[key] = stream.read()
    except Exception as error:  # noqa: BLE001 - поток чужой команды
        captured[f"{key}_error"] = f"ошибка чтения вывода: {error}"
    finally:
        try:
            stream.close()
        except OSError:
            pass


def _run_gate(command: list[str], root: Path, timeout_s: int,
              env: dict[str, str]) -> tuple[int | None, str, str]:
    """Код выхода и вывод команды; None — команда не запускается или
    таймаут, причина третьим элементом. Без shell-интерпретации, в
    окружении проекта; таймаут завершает группу процессов."""
    try:
        proc = subprocess.Popen(
            command, cwd=root, shell=False, stdout=subprocess.PIPE,
            stderr=subprocess.PIPE, text=True, encoding="utf-8",
            errors="backslashreplace", env=env, start_new_session=True)
    except FileNotFoundError:
        return None, "", f"команда не найдена: {command[0]}"
    except OSError as e:
        return None, "", f"команда не запускается: {e}"
    captured: dict[str, str] = {}
    readers = [
        threading.Thread(target=_read_stream,
                         args=(proc.stdout, captured, "out"), daemon=True),
        threading.Thread(target=_read_stream,
                         args=(proc.stderr, captured, "err"), daemon=True),
    ]
    for reader in readers:
        reader.start()
    started = time.monotonic()
    timed_out = False
    while True:
        code = proc.poll()
        if code is not None and not any(
                reader.is_alive() for reader in readers):
            break
        if time.monotonic() - started >= timeout_s:
            timed_out = True
            break
        if code is None:
            try:
                proc.wait(timeout=WAIT_SLICE_S)
            except subprocess.TimeoutExpired:
                pass
        else:
            time.sleep(WAIT_SLICE_S)
    if timed_out:
        confirmed = _terminate_group(proc)
        reason = f"таймаут {timeout_s} с"
        if not confirmed:
            reason += "; завершение группы процессов не подтверждено"
        for reader in readers:
            reader.join(GROUP_WAIT_S)
        errors = [captured[key] for key in ("out_error", "err_error")
                  if key in captured]
        if errors:
            reason += "; " + "; ".join(errors)
        return None, "", reason
    for reader in readers:
        reader.join()
    errors = [captured[key] for key in ("out_error", "err_error")
              if key in captured]
    if errors:
        return None, "", "; ".join(errors)
    return proc.returncode, captured.get("out", ""), captured.get("err", "")


def main(argv: list[str] | None = None) -> int:
    force_utf8_output()
    parser = argparse.ArgumentParser(
        prog="run_gates",
        description="Исполнитель механических гейтов установленных паков.")
    parser.add_argument("project", help="корень проекта с .agents/packs/")
    parser.add_argument("--stage", default=DEFAULT_STAGE,
                        help="фаза гейтов: pre-merge или post-merge")
    args = parser.parse_args(argv)
    stage = args.stage
    if stage not in STAGES:
        print(f"gates: неизвестная фаза: {redact(stage)!r}", file=sys.stderr)
        return 2
    root = Path(args.project)
    if root.exists() and not root.is_dir():
        print(f"gates: ожидается каталог: {str(root)!r}", file=sys.stderr)
        return 2
    if not root.is_dir():
        print(f"gates: каталог не существует: {str(root)!r}", file=sys.stderr)
        return 2
    packs_root = root / ".agents" / "packs"
    if packs_root.exists() and not packs_root.is_dir():
        print(f"gates: ожидается каталог паков: {str(packs_root)!r}",
              file=sys.stderr)
        return 2
    packs = sorted(path for path in packs_root.iterdir() if path.is_dir()) \
        if packs_root.is_dir() else []
    if not packs:
        print("паков нет: гейтов 0")
        return 0
    # Phase 1: validate every manifest before any gate runs — the refusal
    # contour (stderr, exit 2, empty stdout) holds for multi-pack installs.
    manifests = []
    for pack in packs:
        try:
            manifest = _load_manifest(pack)
            name, _type, _version = check_manifest(pack, manifest)
        except PackError as e:
            print(f"gates: {redact(str(e))}", file=sys.stderr)
            return 2
        manifests.append((name, manifest))
    empty_packs = [name for name, manifest in manifests
                   if not manifest.get("gates")]
    if empty_packs:
        print("пак без гейтов: "
              + ", ".join(redact(name) for name in empty_packs))
    # Phase 2: execute the gates of the validated packs.
    phase_gates = []
    for name, manifest in manifests:
        for gate in manifest.get("gates", []):
            if gate.get("stage", DEFAULT_STAGE) == stage:
                phase_gates.append((name, gate))
    if not phase_gates:
        if any(manifest.get("gates") for _name, manifest in manifests):
            print(f"гейтов фазы {stage}: 0")
        print("✓ гейты паков: 0 пройдено")
        return 0
    env = _gate_env(stage)
    total = 0
    red = 0
    for name, gate in phase_gates:
        total += 1
        expected = gate.get("expect_exit", 0)
        timeout_s = gate.get("timeout_s", TIMEOUT_S)
        code, out, err = _run_gate(gate["command"], root, timeout_s, env)
        label = redact(f"{name}/{gate['name']}")
        if code is None:
            red += 1
            print(f"✗ гейт {label}: {redact(err)}")
            continue
        if code == expected:
            print(f"✓ гейт {label}: exit {code}")
        else:
            red += 1
            print(f"✗ гейт {label}: ожидался exit {expected}, "
                  f"получен {code}")
        for stream_text in (out, err):
            if stream_text.strip():
                for line in stream_text.splitlines():
                    print(f"    {redact(line)}")
    if red:
        print(f"гейты паков: {red} из {total} красные")
        return 1
    print(f"✓ гейты паков: {total} пройдено")
    return 0


if __name__ == "__main__":
    sys.exit(main())
