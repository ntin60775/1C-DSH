#!/usr/bin/env python3
"""start_1c_db.sh: резолв обработки по ОС хоста, дедлайн wait_client,
гард stand-замка (Т3), конфиг инстансов с fail-loud (Т4).

- Резолв epf (v0.4.51, ROCTUP/1c-mcp-toolkit#34): файл под ОС хоста,
  явный 1c_db.epf_path перекрывает детект — через --print-config.
- wait_client (#36): выход по стенному дедлайну, не по счётчику итераций.
- Гард stand-замка (мультистенд Т3): второй старт отказан, владение
  клиенту, release-on-stop, серверная база не замкивается.
- Провал ожидания (Т12): сообщение ведёт к `--status` с корнем и путём
  скрипта, инстанс-стенд — с `--instance`.
- Инстансы (мультистенд Т4): --instance X без файла/инстанса, с битым
  YAML или неполными полями — exit 2 с перечнем и путём к образцу;
  годная запись останавливается громко (рантайм — Т5); пароль из конфига
  не печатается; моно-режим без --instance живёт как раньше.

spec: docs/plans/tree-base-isolation.md, «Готово» 1 — root факта и реестр
владельцев порта: старт пишет `root`/`{root, treeKey, pid, url}` и снимает
запись при остановке; `--stop`/усыновление pid — только доказанно своё
дерево (реестр либо собственный pidfile).

spec: docs/plans/worktree-db-url.md, «Г4»; tickets/worktree-db-url/
03-diagnostics.md, К3.1 — `start_1c_db.sh --status` делегирует сборке и
отказывает по правилу адреса: ворктри без своего стенда и `db-share` —
exit 2 с корнем и командой подъёма, свой факт снимает отказ."""
import json
import os
import shlex
import subprocess
import sys
import tempfile
import time
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(Path(__file__).resolve().parent))
import _lib

sys.path.insert(0, str(REPO / "scripts"))
import contour_paths as cp  # noqa: E402

SCRIPT = REPO / "scripts" / "start_1c_db.sh"


def expected_os_epf() -> str:
    if sys.platform.startswith("linux"):
        return "tools/mcp/MCP_Toolkit_linux.epf"
    if sys.platform == "darwin":
        return "tools/mcp/MCP_Toolkit_macos.epf"
    return "tools/mcp/MCP_Toolkit.epf"


def print_config(proj: Path):
    return subprocess.run(
        ["bash", str(SCRIPT), str(proj), "--print-config"],
        capture_output=True, text=True, cwd=str(tmp),
        env=dict(os.environ),
    )


def write_cfg(proj: Path, cfg: str):
    d = proj / ".dsh" / "1c"
    d.mkdir(parents=True, exist_ok=True)
    (d / "contour.json").write_text(cfg, encoding="utf-8")


tmp = Path(tempfile.mkdtemp(prefix="start-1c-db-cfg-"))
try:
    # 1. без 1c_db-секции — детект по ОС хоста
    proj = tmp / "plain"
    write_cfg(proj, '{"1c": {}}')
    r = print_config(proj)
    fields = r.stdout.split()
    _lib.check(
        "без epf_path резолв идёт в файл текущей ОС + mode по ОС",
        r.returncode == 0 and len(fields) in (4, 5)
        and fields[2] == expected_os_epf()
        and fields[3] == ("proxy" if sys.platform.startswith("linux") else "embedded"),
        f"rc={r.returncode}, stdout={r.stdout!r}, stderr={r.stderr[:200]!r}",
    )
    _lib.check(
        "--print-config: url/порт дефолтные",
        fields[0] == "http://127.0.0.1:6003/mcp" and fields[1] == "6003",
        f"fields={fields}",
    )

    # 1b. T1: конфликты экрана — отказ до подъёма прокси
    def starter(*args):
        return subprocess.run(["bash", str(SCRIPT), str(proj), *args],
                              capture_output=True, text=True, cwd=str(tmp),
                              env=dict(os.environ))

    r = starter("--visible", "--display", "98")
    _lib.check("T1: --visible и --display вместе — отказ",
               r.returncode == 2 and "вместе не определяются" in r.stderr,
               f"rc={r.returncode}, err={r.stderr[:200]!r}")
    r = starter("--visible", "--headless")
    _lib.check("T1: --visible и --headless вместе — отказ",
               r.returncode == 2 and "вместе не определяются" in r.stderr,
               f"rc={r.returncode}, err={r.stderr[:200]!r}")
    r = starter("--display", "abc")
    _lib.check("T1: --display не число — отказ",
               r.returncode == 2 and "нужен номер" in r.stderr,
               f"rc={r.returncode}, err={r.stderr[:200]!r}")
    r = starter("--stop", "--display", "98")
    _lib.check("T1: --display вне подъёма — отказ",
               r.returncode == 2 and "только при подъёме" in r.stderr,
               f"rc={r.returncode}, err={r.stderr[:200]!r}")

    # 2. явный epf_path перекрывает детект (том же ОС-логики не трогает)
    proj = tmp / "explicit"
    write_cfg(proj, '{"1c_db": {"epf_path": "tools/mcp/Custom.epf"}}')
    fields = print_config(proj).stdout.split()
    _lib.check(
        "явный 1c_db.epf_path берётся как есть",
        fields[2] == "tools/mcp/Custom.epf",
        f"fields={fields}",
    )

    # 3. пустой epf_path — не «файл с пустым именем», а детект
    proj = tmp / "empty"
    write_cfg(proj, '{"1c_db": {"epf_path": ""}}')
    fields = print_config(proj).stdout.split()
    _lib.check(
        "пустой epf_path ведёт себя как незаданный (детект по ОС)",
        fields[2] == expected_os_epf(),
        f"fields={fields}",
    )

    # 4. url с кастомным портом и channel доезжают до запуска прокси
    proj = tmp / "port"
    write_cfg(proj, '{"1c_db": {"url": "http://127.0.0.1:6005/mcp", "channel": "t1"}}')
    fields = print_config(proj).stdout.split()
    _lib.check(
        "порт из url и channel пробрасываются в скрипт",
        fields[1] == "6005" and fields[4] == "t1",
        f"fields={fields}",
    )
    # 5. wait_client #36: дедлайн по стенному времени, не по числу итераций.
    #    Пока клиент не подключён, прокси удерживает execute_code и каждая
    #    проверка стоит ~30 с — счётчик итераций раздувал фазу до ~2 часов.
    harness = f"""set -euo pipefail
eval "$(sed -n '/^wait_client() {{/,/^}}/p' {SCRIPT})"
URL="http://127.0.0.1:65535/mcp"; PROBE_URL="$URL"; LOG="{tmp}/fake.log"
client_alive() {{ return 1; }}
export WAIT_DEADLINE=3
start=$(date +%s)
rc=0; wait_client тест || rc=$?
echo "dur=$(($(date +%s)-start)) rc=$rc"
unset WAIT_DEADLINE
n=0
client_alive() {{ n=$((n+1)); [ "$n" -ge 3 ]; }}
wait_client тест2 && echo "ok=$n"
"""
    r = subprocess.run(["bash", "-c", harness], capture_output=True, text=True)
    dur = next((ln for ln in r.stdout.splitlines() if ln.startswith("dur=")), "")
    waited = int(dur[4:].split()[0]) if dur else -1
    _lib.check(
        "wait_client: клиент не пришёл — выход 1 по дедлайну (~WAIT_DEADLINE с)",
        "rc=1" in dur and 2 <= waited <= 12,
        f"dur={dur!r}, stdout={r.stdout!r}",
    )
    _lib.check(
        "wait_client: честное сообщение с дедлайном вместо «~420с»",
        "не подключился за 0 мин" in r.stderr,
        f"stderr={r.stderr!r}",
    )
    _lib.check(
        "wait_client: подключившийся клиент завершает фазу успехом",
        r.returncode == 0 and "ok=3" in r.stdout and "✓ подключён" in r.stdout,
        f"rc={r.returncode}, stdout={r.stdout!r}",
    )

    # 5b. Т12: провал ожидания ведёт к --status (носитель Т6/Т11) с корнем и
    #     путём скрипта, инстанс-стенд — с --instance; вопрос о новой базе
    #     остаётся порядком причин. Функция извлекается из скрипта.
    def wait_failed(instance: str = ""):
        harness = f"""set -u
SELF_DIR={shlex.quote(str(REPO / "scripts"))}
ROOT={shlex.quote(str(tmp))}
INSTANCE={shlex.quote(instance)}
eval "$(sed -n '/^client_wait_failed() {{/,/^}}/p' {shlex.quote(str(SCRIPT))})"
rc=0
( client_wait_failed ) || rc=$?
echo "rc=$rc"
"""
        return subprocess.run(["bash", "-c", harness],
                              capture_output=True, text=True)

    r = wait_failed()
    _lib.check(
        "провал ожидания: сообщение ведёт к --status с корнем и путём скрипта",
        r.stdout.strip().endswith("rc=1")
        and "--status" in r.stderr
        and str(REPO / "scripts") in r.stderr
        and str(tmp) in r.stderr
        and "--instance" not in r.stderr,
        f"stdout={r.stdout!r}, stderr={r.stderr!r}",
    )
    _lib.check(
        "провал ожидания: вопрос о новой базе сохранён",
        "НОВАЯ или перезалитая" in r.stderr,
        f"stderr={r.stderr!r}",
    )
    _lib.check(
        "провал ожидания: инстанс-стенд — --status --instance <имя>",
        "--status --instance inst2" in wait_failed("inst2").stderr,
        f"stderr={wait_failed('inst2').stderr!r}",
    )

    # 6. Т3 гард stand-замка: второй старт отказан, владение клиенту, release-on-stop.
    #    Функция гарда извлекается из скрипта и гоняется с реальными процессами;
    #    release проверяется полным --stop'ом скрипта (без подъёма стенда).
    #    contour.json уводит проект на свободный порт: stop_proxy добивает
    #    владельца порта без проверки принадлежности — дефолтный 6003 опасен.
    import shlex
    proj = tmp / "guard"
    write_cfg(proj, '{"1c_db": {"url": "http://127.0.0.1:6123/mcp"}}')
    (proj / "v8project.local.yaml").write_text(
        'infobases:\n  origin:\n    connection: File=build/ib\n', encoding="utf-8")
    hooks_dir = str(REPO / "scripts")
    state_dir = tmp / "state"
    # тестовый процесс и harness/скрипт должны видеть один каталог состояния
    os.environ["DSH_1C_STATE_DIR"] = str(state_dir)
    func = subprocess.run(
        ["bash", "-c", f"sed -n '/^stand_lock_py()/,/^}}/p' {SCRIPT}"],
        capture_output=True, text=True).stdout
    harness = (f"set -uo pipefail\n"
               f"ROOT={shlex.quote(str(proj))}\n"
               f"HOOKS_DIR={shlex.quote(hooks_dir)}\n"
               f"export DSH_1C_STATE_DIR={shlex.quote(str(state_dir))}\n"
               f"{func}\n"
               f'"$@"\n')
    hpath = tmp / "guard-harness.sh"
    hpath.write_text(harness, encoding="utf-8")
    sys.path.insert(0, hooks_dir)
    import ib_lock as _ib
    guard_env = dict(os.environ)

    def guard(*args):
        return subprocess.run(["bash", str(hpath), "stand_lock_py", *args],
                              capture_output=True, text=True, env=guard_env)

    owner = subprocess.Popen(["sleep", "30"])
    other = subprocess.Popen(["sleep", "30"])
    pidfile = None
    try:
        r = guard("take", str(owner.pid))
        _lib.check("гард: первый владелец берёт stand-замок", r.returncode == 0,
                   f"rc={r.returncode}, err={r.stderr[:200]!r}")
        r = guard("take", str(other.pid))
        _lib.check("гард: второй старт отказан exit 2", r.returncode == 2,
                   f"rc={r.returncode}, err={r.stderr[:200]!r}")
        _lib.check("гард: отказ называет pid владельца", str(owner.pid) in r.stderr,
                   f"err={r.stderr[:200]!r}")
        r = guard("transfer", str(owner.pid), str(other.pid))
        held = _ib.stand_lock_status(str(proj), "File=build/ib")
        _lib.check("гард: владение передано клиенту",
                   r.returncode == 0 and bool(held) and held.get("pid") == other.pid,
                   f"rc={r.returncode}, held={held!r}")
        # release при остановке стенда: полный --stop по PIDFILE
        pidhash = subprocess.run(
            ["bash", "-c",
             f"printf %s {shlex.quote(str(proj))} | sha1sum | cut -c1-8"],
            capture_output=True, text=True).stdout.strip()
        pidfile = Path("/tmp") / f"1c-db-{pidhash}.pid"
        pidfile.write_text(f"{other.pid}\n", encoding="utf-8")
        # инвариант Т3: при ЖИВОМ клиенте замок не снимается (release-ветка)
        r = guard("release", str(other.pid))
        held = _ib.stand_lock_status(str(proj), "File=build/ib")
        _lib.check("гард: release при живом клиенте замок не снимает",
                   r.returncode == 0 and held is not None,
                   f"rc={r.returncode}, held={held!r}, err={r.stderr[:200]!r}")
        # --stop (Т7): клиент из pid-файла, переживший маркер, добивается по
        # pid — замок выпускается фактом его смерти, а не мимо живого
        r = subprocess.run(["bash", str(SCRIPT), str(proj), "--stop"],
                           capture_output=True, text=True, env=guard_env)
        for _ in range(50):  # смерть от kill мгновенная; на базе клиент жив
            if other.poll() is not None:
                break
            time.sleep(0.1)
        held = _ib.stand_lock_status(str(proj), "File=build/ib")
        _lib.check("гард: --stop добивает живого клиента по pid и выпускает замок",
                   r.returncode == 0 and not Path(f"/proc/{other.pid}/stat").exists()
                   and held is None
                   and "добиваю по pid" in r.stderr,
                   f"rc={r.returncode}, held={held!r}, err={r.stderr[:200]!r}")
        # мёртвый клиент — повторный --stop идёт штатно
        r = subprocess.run(["bash", str(SCRIPT), str(proj), "--stop"],
                           capture_output=True, text=True, env=guard_env)
        held = _ib.stand_lock_status(str(proj), "File=build/ib")
        _lib.check("гард: после stop замок выпущен", r.returncode == 0 and held is None,
                   f"rc={r.returncode}, held={held!r}")
        r = guard("take", str(owner.pid))
        _lib.check("гард: после stop взятие проходит", r.returncode == 0,
                   f"rc={r.returncode}, err={r.stderr[:200]!r}")
        # гард файловой базы: серверную связь не замкивает (зеркало гейта)
        srv = tmp / "guard-srv"
        srv.mkdir()
        (srv / "v8project.local.yaml").write_text(
            'infobases:\n  origin:\n    connection: Srvr="host";Ref="erp";\n', encoding="utf-8")
        harness_srv = (f"set -uo pipefail\n"
                       f"ROOT={shlex.quote(str(srv))}\n"
                       f"HOOKS_DIR={shlex.quote(hooks_dir)}\n"
                       f"export DSH_1C_STATE_DIR={shlex.quote(str(state_dir))}\n"
                       f"{func}\n"
                       f'"$@"\n')
        hsrv = tmp / "guard-harness-srv.sh"
        hsrv.write_text(harness_srv, encoding="utf-8")
        r = subprocess.run(["bash", str(hsrv), "stand_lock_py", "take", str(owner.pid)],
                           capture_output=True, text=True, env=guard_env)
        held = _ib.stand_lock_status(str(srv), 'Srvr="host";Ref="erp";')
        _lib.check("гард: серверная база не замкивается",
                   r.returncode == 0 and held is None, f"rc={r.returncode}, held={held!r}")
        # проводка живёт в потоке скрипта: take до запуска клиента,
        # transfer после, release в stop-ветке
        script_text = SCRIPT.read_text(encoding="utf-8")
        take_at = script_text.find('stand_lock_py take "$$"')
        launch_at = script_text.find('launch_client "$CARG"')
        transfer_at = script_text.find("stand_lock_py transfer")
        release_at = script_text.find("stand_lock_py release")
        stop_at = script_text.find("MODE == stop")
        _lib.check("гард: проводка take→launch→transfer в потоке скрипта",
                   0 < take_at < launch_at < transfer_at,
                   f"take={take_at}, launch={launch_at}, transfer={transfer_at}")
        _lib.check("гард: release внутри stop-ветки",
                   stop_at != -1 and release_at > stop_at,
                   f"stop={stop_at}, release={release_at}")
    finally:
        for proc in (owner, other):
            proc.kill()
            proc.wait()
        if pidfile is not None:
            pidfile.unlink(missing_ok=True)

    # 7. Т4 fail-loud db-instances.yaml: --instance X без файла / без инстанса /
    #    с битым YAML / с неполными полями — exit 2 с перечнем недостающего и
    #    путём к образцу; годная запись останавливается громко (рантайм — Т5,
    #    фолбэк на main запрещён); пароль из конфига не печатается; моно-режим
    #    (файла нет, --instance нет) живёт как раньше. Все вызовы идут через
    #    --print-config: валидация стоит до контурного чтения, а на базовом
    #    дереве --instance игнорируется и print-config отвечает 0 — краснота
    #    без подъёма стенда. Фикс-проект несёт v8project.local.yaml: отказ при
    #    наличном main-фолбэке — прямое доказательство его запрета.
    proj = tmp / "instances"
    proj.mkdir()
    (proj / "v8project.local.yaml").write_text(
        'infobases:\n  origin:\n    connection: File=build/ib\n', encoding="utf-8")

    def run_instance(root, *args):
        return subprocess.run(
            ["bash", str(SCRIPT), str(root), "--print-config", *args],
            capture_output=True, text=True, env=dict(os.environ),
        )

    r = run_instance(proj, "--instance", "base2")
    _lib.check("Т4: --instance без db-instances.yaml — exit 2",
               r.returncode == 2, f"rc={r.returncode}, err={r.stderr[:300]!r}")
    _lib.check("Т4: отказ называет файл, образец и перечень полей",
               "db-instances.yaml" in r.stderr
               and "db-instances.example.yaml" in r.stderr
               and "connection" in r.stderr,
               f"err={r.stderr[:300]!r}")

    cfg_dir = proj / ".dsh" / "1c"
    cfg_dir.mkdir(parents=True)
    cfg = cfg_dir / "db-instances.yaml"

    def write_instances(text: str):
        cfg.write_text(text, encoding="utf-8")

    # -- Требующие наличия main-связи кейсы не проходят дальше валидации:
    #    все кейсы этого блока должны падать именно на ветке инстанса.
    write_instances(
        "instances:\n"
        "  other:\n"
        "    connection: File=build/ib\n"
        "    user: u\n"
        "    password: p\n")
    r = run_instance(proj, "--instance", "base2")
    _lib.check("Т4: чужой инстанс — exit 2 с перечнем имеющихся",
               r.returncode == 2 and "other" in r.stderr,
               f"rc={r.returncode}, err={r.stderr[:300]!r}")

    write_instances("instances:\n\tbase2:\n")
    r = run_instance(proj, "--instance", "base2")
    _lib.check("Т4: битый YAML (таб в отступе) — exit 2 со строкой файла",
               r.returncode == 2 and "строка 2" in r.stderr,
               f"rc={r.returncode}, err={r.stderr[:300]!r}")

    write_instances("")
    r = run_instance(proj, "--instance", "base2")
    _lib.check("Т4: пустой файл — exit 2 «нет ключа instances:»",
               r.returncode == 2 and "instances" in r.stderr,
               f"rc={r.returncode}, err={r.stderr[:300]!r}")

    write_instances("stnances:\n  base2:\n")
    r = run_instance(proj, "--instance", "base2")
    _lib.check("Т4: посторонний верхний ключ — exit 2",
               r.returncode == 2 and "instances:" in r.stderr,
               f"rc={r.returncode}, err={r.stderr[:300]!r}")

    write_instances("instances:\n  base2: 5\n")
    r = run_instance(proj, "--instance", "base2")
    _lib.check("Т4: скаляр вместо словаря полей — exit 2",
               r.returncode == 2 and "вложенный" in r.stderr,
               f"rc={r.returncode}, err={r.stderr[:300]!r}")

    write_instances(
        "instances:\n  base2:\n    connection: File=build/ib\n"
        "  base2:\n    connection: File=build/ib2\n")
    r = run_instance(proj, "--instance", "base2")
    _lib.check("Т4: повторное имя инстанса — exit 2",
               r.returncode == 2 and "повторно" in r.stderr,
               f"rc={r.returncode}, err={r.stderr[:300]!r}")

    write_instances("instances:\n  base2\n    connection: File=build/ib\n")
    r = run_instance(proj, "--instance", "base2")
    _lib.check("Т4: ключ без двоеточия — exit 2 со строкой",
               r.returncode == 2 and "строка 2" in r.stderr,
               f"rc={r.returncode}, err={r.stderr[:300]!r}")

    cfg.write_bytes("instances:\n  base2:\n    connection: \xff\xfe\n".encode("latin-1"))
    r = run_instance(proj, "--instance", "base2")
    _lib.check("Т4: не-UTF-8 байты — exit 2 с причиной",
               r.returncode == 2 and "UTF-8" in r.stderr,
               f"rc={r.returncode}, err={r.stderr[:300]!r}")

    # пароль в фикстуре задан и в отказе не фигурирует: перечень — только
    # имена недостающих полей (граница тикета «пароль в лог и чат не печатается»)
    write_instances("instances:\n  base2:\n    connection: File=build/ib\n"
                    "    password: S3cret-PW-z9\n")
    r = run_instance(proj, "--instance", "base2")
    _lib.check("Т4: неполные поля — exit 2 с перечнем user",
               r.returncode == 2 and "не заполнены поля user" in r.stderr,
               f"rc={r.returncode}, err={r.stderr[:300]!r}")
    _lib.check("Т4: пароль не печатается в отказе",
               "S3cret-PW-z9" not in r.stderr,
               f"err={r.stderr[:300]!r}")

    # пустой password — база без пароля (решение оператора 06.11, приёмка
    # Т8: демо-учётка была без пароля); поле password обязано присутствовать
    write_instances("instances:\n  base2:\n    connection: File=build/ib\n"
                    "    user: u\n    password: \"\"\n")
    r = run_instance(proj, "--instance", "base2")
    _lib.check("Т4: пустой password — валидная запись (база без пароля)",
               r.returncode == 0 and len(r.stdout.split()) == 5,
               f"rc={r.returncode}, out={r.stdout!r}, err={r.stderr[:300]!r}")
    write_instances("instances:\n  base2:\n    connection: File=build/ib\n"
                    "    user: u\n")
    r = run_instance(proj, "--instance", "base2")
    _lib.check("Т4: поле password отсутствует — отказ (явный password: \"\" для безпарольной)",
               r.returncode == 2 and "password" in r.stderr,
               f"rc={r.returncode}, err={r.stderr[:300]!r}")
    write_instances("instances:\n  base2:\n    connection: \"\"\n"
                    "    user: u\n    password: p\n")
    r = run_instance(proj, "--instance", "base2")
    _lib.check("Т4: пустой connection — отказ (пустота валидна только у password)",
               r.returncode == 2 and "connection" in r.stderr
               and "может быть пустым" in r.stderr,
               f"rc={r.returncode}, err={r.stderr[:300]!r}")

    write_instances(
        "instances:\n"
        "  base2:\n"
        "    channel: base2\n"
        "    connection: File=build/ib/base2\n"
        "    user: u\n"
        "    password: p\n"
        "    display: 98\n"
        "    publish_port: 6011\n"
        "    chanel: опечатка\n")
    r = run_instance(proj, "--instance", "base2")
    _lib.check("Т4: неизвестное поле (опечатка chanel) — exit 2, не тихий пропуск",
               r.returncode == 2 and "chanel" in r.stderr,
               f"rc={r.returncode}, err={r.stderr[:300]!r}")

    write_instances(
        "instances:\n"
        "  base2:\n"
        "    channel: base2\n"
        "    connection: File=build/ib/base2\n"
        "    user: u\n"
        "    password: p\n"
        "    display: 98\n"
        "    publish_port: 6011\n")
    r = run_instance(proj, "--instance", "base2")
    _lib.check("Т4/Т5: годная запись — print-config проходит (рантайм Т5 не блокирует)",
               r.returncode == 0 and len(r.stdout.split()) == 5
               and r.stdout.split()[4] == "base2",
               f"rc={r.returncode}, out={r.stdout!r}, err={r.stderr[:300]!r}")
    r = run_instance(proj, "--instance=base2")
    _lib.check("Т4/Т5: форма --instance=base2 распознаётся (канал в print-config)",
               r.returncode == 0 and len(r.stdout.split()) == 5
               and r.stdout.split()[4] == "base2",
               f"rc={r.returncode}, err={r.stderr[:300]!r}")
    r = run_instance(proj, "--instance", "")
    _lib.check("Т4: пустое имя инстанса — отказ, не тихий main",
               r.returncode == 2,
               f"rc={r.returncode}, err={r.stderr[:300]!r}")
    r = run_instance(proj, "--instance", "a", "--instance", "b")
    _lib.check("Т4: повторный --instance — отказ",
               r.returncode == 2,
               f"rc={r.returncode}, err={r.stderr[:300]!r}")
    r = run_instance(proj, "--instance", "--print-config")
    _lib.check("Т4: значение-флаг (--instance --print-config) — отказ",
               r.returncode == 2,
               f"rc={r.returncode}, err={r.stderr[:300]!r}")

    # образец копируется как есть → fail-loud направляет на заполнение user
    # (password: "" в образце валиден — база без пароля); образца на базовом
    # дереве нет — кейс инвариант поставки, не краснота
    sample = REPO / "templates" / "db-instances.example.yaml"
    if sample.is_file():
        write_instances(sample.read_text(encoding="utf-8"))
        r = run_instance(proj, "--instance", "base2")
        _lib.check("Т4: образец как есть — отказ только по пустому user",
                   r.returncode == 2 and "полей user" in r.stderr
                   and "полей user, password" not in r.stderr,
                   f"rc={r.returncode}, err={r.stderr[:300]!r}")

    mono = tmp / "mono"
    mono.mkdir()
    r = subprocess.run(
        ["bash", str(SCRIPT), str(mono), "--print-config"],
        capture_output=True, text=True, env=dict(os.environ),
    )
    _lib.check("Т4: моно-режим (файла нет, --instance нет) — прежний путь",
               r.returncode == 0 and expected_os_epf() in r.stdout,
               f"rc={r.returncode}, out={r.stdout!r}")

    # 8. Т5 рантайм --instance: клиент/Xvfb/WM — ключи от (корень|инстанс),
    #    pid/лог прокси — общие от корня; print-config несёт канал инстанса;
    #    связь собирается из записи (абсолютный File=, Usr/Pwd); дисплей —
    #    поле → аренда 90–189 с пропуском занятых → исчерпание exit 2.
    #    Всё через prelude-гарнесс (до контурного чтения — стенда нет),
    #    print-config и извлекаемые pick_display/instances_py.
    rt = tmp / "rt"
    rt.mkdir()
    (rt / "v8project.local.yaml").write_text(
        'infobases:\n  origin:\n    connection: File=build/ib\n', encoding="utf-8")
    (rt / ".dsh" / "1c").mkdir(parents=True)
    (rt / ".dsh" / "1c" / "db-instances.yaml").write_text(
        "instances:\n"
        "  base2:\n"
        "    channel: ch2\n"
        "    connection: File=build/ib/base2\n"
        "    user: u2\n"
        "    password: p2\n"
        "    display: 98\n"
        "    publish_port: 6011\n"
        "  base3:\n"
        "    connection: File=build/ib/base3\n"
        "    user: u3\n"
        "    password: p3\n",
        encoding="utf-8")

    # prelude скрипта до контурного чтения: разбор args + все рантайм-пути
    txt = SCRIPT.read_text(encoding="utf-8")
    marker = "# ── контурные url"
    if marker not in txt:
        raise AssertionError("маркер prelude исчез из скрипта — поправь тест")
    prelude = txt[: txt.index(marker)]
    hpath = tmp / "rt-prelude.sh"
    hpath.write_text(prelude + (
        '\nprintf \'PID=%s\\nLOG=%s\\nXVFB=%s\\nWM=%s\\nXLOG=%s\\nWMLOG=%s\\n'
        'PPID_=%s\\nPLOG=%s\\n\' '
        '"$PIDFILE" "$LOG" "$XVFB_PIDFILE" "$WM_PIDFILE" "$XVFB_LOG" "$WM_LOG" '
        '"$PROXY_PIDFILE" "$PROXY_LOG"\n'), encoding="utf-8")

    def prelude_paths(root, *args):
        r = subprocess.run(["bash", str(hpath), str(root), *args],
                           capture_output=True, text=True, env=dict(os.environ))
        kv = {}
        for ln in r.stdout.splitlines():
            if "=" in ln:
                k, _, v = ln.partition("=")
                kv[k] = v
        return r, kv

    r1, kv1 = prelude_paths(rt, "--instance", "base2")
    r2, kv2 = prelude_paths(rt, "--instance", "base3")
    r3, kv3 = prelude_paths(rt)
    # тот же инстанс в другом проекте: ключ обязан зависеть и от корня
    other_proj = tmp / "rt2"
    other_proj.mkdir()
    (other_proj / ".dsh" / "1c").mkdir(parents=True)
    (other_proj / ".dsh" / "1c" / "db-instances.yaml").write_text(
        "instances:\n  base2:\n    connection: File=build/ib\n"
        "    user: u\n    password: p\n", encoding="utf-8")
    _, kv4 = prelude_paths(other_proj, "--instance", "base2")
    client_keys = ("PID", "LOG", "XVFB", "WM", "XLOG", "WMLOG")
    _lib.check("Т5: prelude прошёл для двух инстансов и mono",
               r1.returncode == 0 and r2.returncode == 0 and r3.returncode == 0,
               f"rc1={r1.returncode}, rc2={r2.returncode}, rc3={r3.returncode}, "
               f"err1={r1.stderr[:200]!r}, err2={r2.stderr[:200]!r}, err3={r3.stderr[:200]!r}")
    _lib.check("Т5: клиентские пути (pid/лог/xvfb/wm+логи) различны по инстансам",
               all(all(k in kv for k in client_keys + ("PPID_", "PLOG"))
                   for kv in (kv1, kv2, kv3))
               and all(kv1[k] != kv2[k] and kv2[k] != kv3[k] and kv1[k] != kv3[k]
                       for k in client_keys),
               f"kv1={kv1}, kv2={kv2}, kv3={kv3}")
    _lib.check("Т5: pid-файл и лог прокси общие на все инстансы и mono",
               all(all(k in kv for k in ("PPID_", "PLOG")) for kv in (kv1, kv2, kv3))
               and all(kv1[k] == kv2[k] == kv3[k] for k in ("PPID_", "PLOG")),
               f"kv1={kv1}, kv2={kv2}, kv3={kv3}")
    _lib.check("Т5: ключ инстанса зависит от корня (одинаковое имя в другом проекте)",
               bool(kv4) and all(kv4[k] != kv1[k] for k in client_keys),
               f"kv1={kv1}, kv4={kv4}")

    # print-config несёт канал инстанса (перекрытие contour.json), дефолт — имя
    (rt / ".dsh" / "1c" / "contour.json").write_text(
        '{"1c_db": {"url": "http://127.0.0.1:6123/mcp", "channel": "mn"}}',
        encoding="utf-8")
    fields = run_instance(rt, "--instance", "base2").stdout.split()
    _lib.check("Т5: print-config учитывает инстанс — канал из записи",
               len(fields) == 5 and fields[4] == "ch2" and fields[1] == "6123",
               f"fields={fields}")
    fields = run_instance(rt, "--instance", "base3").stdout.split()
    _lib.check("Т5: канал без поля — имя инстанса",
               len(fields) == 5 and fields[4] == "base3",
               f"fields={fields}")
    fields = subprocess.run(
        ["bash", str(SCRIPT), str(rt), "--print-config"],
        capture_output=True, text=True, env=dict(os.environ)).stdout.split()
    _lib.check("Т5: mono print-config — канал из contour.json",
               len(fields) == 5 and fields[4] == "mn",
               f"fields={fields}")

    # связь из записи: абсолютный File= от корня, Usr/Pwd из полей
    func = subprocess.run(
        ["bash", "-c", f"sed -n '/^instances_py()/,/^}}/p' {SCRIPT}"],
        capture_output=True, text=True).stdout
    iharness = (f"set -uo pipefail\n"
                f"ROOT={shlex.quote(str(rt))}\n"
                f"{func}\n"
                f"instances_py \"$@\"\n")
    ipath = tmp / "rt-instances.sh"
    ipath.write_text(iharness, encoding="utf-8")
    r = subprocess.run(["bash", str(ipath), "base2"],
                       capture_output=True, text=True, env=dict(os.environ))
    want_conn = f'File={rt.resolve()}/build/ib/base2;Usr="u2";Pwd="p2"'
    _lib.check("Т5: связь base2 — абсолютный File= + Usr/Pwd из записи",
               r.returncode == 0 and f"connection\t{want_conn}" in r.stdout
               and "channel\tch2" in r.stdout and "display\t98" in r.stdout,
               f"rc={r.returncode}, out={r.stdout!r}, err={r.stderr[:200]!r}")
    r = subprocess.run(["bash", str(ipath), "base3"],
                       capture_output=True, text=True, env=dict(os.environ))
    want3 = f'File={rt.resolve()}/build/ib/base3;Usr="u3";Pwd="p3"'
    _lib.check("Т5: связь base3 — полная строка своя, канал — имя, display пуст",
               r.returncode == 0 and f"connection\t{want3}" in r.stdout
               and "channel\tbase3" in r.stdout and "display\t" in r.stdout
               and not any(ln.startswith("display\t") and ln != "display\t" for ln in r.stdout.splitlines()),
               f"rc={r.returncode}, out={r.stdout!r}, err={r.stderr[:200]!r}")
    # канал/дисплей валидируются: недопустимый канал схлопывает инстансы
    # в default у прокси (изоляция ломается), display с двоеточием ломает путь
    (rt / ".dsh" / "1c" / "db-instances.yaml").write_text(
        "instances:\n  base2:\n    connection: File=build/ib/base2\n"
        "    user: u\n    password: p\n    channel: База2\n",
        encoding="utf-8")
    r = subprocess.run(["bash", str(ipath), "base2"],
                       capture_output=True, text=True, env=dict(os.environ))
    _lib.check("Т5: кириллический канал — отказ (не тихий default)",
               r.returncode == 2 and "channel" in r.stderr and "default" in r.stderr,
               f"rc={r.returncode}, err={r.stderr[:300]!r}")
    (rt / ".dsh" / "1c" / "db-instances.yaml").write_text(
        "instances:\n  base2:\n    connection: File=build/ib/base2\n"
        "    user: u\n    password: p\n    display: :98\n",
        encoding="utf-8")
    r = subprocess.run(["bash", str(ipath), "base2"],
                       capture_output=True, text=True, env=dict(os.environ))
    _lib.check("Т5: display с двоеточием — отказ с подсказкой формата",
               r.returncode == 2 and "без двоеточия" in r.stderr,
               f"rc={r.returncode}, err={r.stderr[:300]!r}")
    # восстановить полную запись для последующих проверок
    (rt / ".dsh" / "1c" / "db-instances.yaml").write_text(
        "instances:\n"
        "  base2:\n"
        "    channel: ch2\n"
        "    connection: File=build/ib/base2\n"
        "    user: u2\n"
        "    password: p2\n"
        "    display: 98\n"
        "    publish_port: 6011\n"
        "  base3:\n"
        "    connection: File=build/ib/base3\n"
        "    user: u3\n"
        "    password: p3\n",
        encoding="utf-8")

    # mono-связь: main наследует user/password из local-оверлея (критерий 3,
    # половина main) — процессный прогон mono-блока CONN (тело heredoc).
    # Якорь — строка CONN= целиком: шапка «python3 - "$ROOT" "$HOOKS_DIR" <<»
    # не уникальна (consumer_state Т4 несёт такую же), первое совпадение
    # врало бы
    script_text = SCRIPT.read_text(encoding="utf-8")
    import re
    m = re.search(
        r'^\s*CONN="\$\(python3 - "\$ROOT" "\$HOOKS_DIR" <<\'PY\'\n(.*?)^PY$',
        script_text, re.M | re.S)
    mono_body = m.group(1) if m else ""
    mc = tmp / "mono-conn"
    mc.mkdir()
    (mc / "v8project.local.yaml").write_text(
        'infobases:\n  origin:\n    connection: File=build/ib\n'
        'user: mu\npassword: mp\n', encoding="utf-8")
    mharness = (f"ROOT={shlex.quote(str(mc))}\n"
                f"HOOKS_DIR={shlex.quote(str(REPO / 'scripts'))}\n"
                f"CONN=\"$(python3 - \"$ROOT\" \"$HOOKS_DIR\" <<'PY'\n"
                f"{mono_body}"
                f"PY\n)\"\n"
                f'printf \'%s\\n\' "$CONN"\n')
    mpath = tmp / "rt-mono-conn.sh"
    mpath.write_text(mharness, encoding="utf-8")
    r = subprocess.run(["bash", str(mpath)], capture_output=True, text=True,
                       env=dict(os.environ))
    want_mono = f'File={mc.resolve()}/build/ib;Usr="mu";Pwd="mp"'
    _lib.check("Т5: mono-связь — резолв origin + Usr/Pwd из local",
               r.returncode == 0 and r.stdout.strip() == want_mono,
               f"rc={r.returncode}, out={r.stdout!r}, err={r.stderr[:300]!r}")

    # mono с пустым паролем и inline-комментарием — форма local.yaml демо на
    # приёмке Т8 (06.11): «password: ''   # комментарий» — пустой пароль,
    # не мусор-строка (решение оператора «безпарольное должно работать»)
    mc2 = tmp / "mono-conn-empty"
    mc2.mkdir()
    (mc2 / "v8project.local.yaml").write_text(
        'infobases:\n  origin:\n    connection: File=build/ib\n'
        "user: mu\npassword: ''   # пароль пользователя; файл вне git (канон контура)\n",
        encoding="utf-8")
    mharness2 = (f"ROOT={shlex.quote(str(mc2))}\n"
                 f"HOOKS_DIR={shlex.quote(str(REPO / 'scripts'))}\n"
                 f"CONN=\"$(python3 - \"$ROOT\" \"$HOOKS_DIR\" <<'PY'\n"
                 f"{mono_body}"
                 f"PY\n)\"\n"
                 f'printf \'%s\\n\' "$CONN"\n')
    mpath2 = tmp / "rt-mono-conn-empty.sh"
    mpath2.write_text(mharness2, encoding="utf-8")
    r = subprocess.run(["bash", str(mpath2)], capture_output=True, text=True,
                       env=dict(os.environ))
    want_empty = f'File={mc2.resolve()}/build/ib;Usr="mu";Pwd=""'
    _lib.check("Т5/Т8: mono с «'' # комментарий» — явный пустой Pwd, без мусора",
               r.returncode == 0 and r.stdout.strip() == want_empty,
               f"rc={r.returncode}, out={r.stdout!r}, err={r.stderr[:300]!r}")
    # пароль с пробелами в кавычках и без комментария — значение целиком
    (mc2 / "v8project.local.yaml").write_text(
        'infobases:\n  origin:\n    connection: File=build/ib\n'
        'user: "mu u"\npassword: "p w"\n', encoding="utf-8")
    r = subprocess.run(["bash", str(mpath2)], capture_output=True, text=True,
                       env=dict(os.environ))
    want_q = f'File={mc2.resolve()}/build/ib;Usr="mu u";Pwd="p w"'
    _lib.check("Т5/Т8: mono кавычные значения с пробелами — снимаются целиком",
               r.returncode == 0 and r.stdout.strip() == want_q,
               f"rc={r.returncode}, out={r.stdout!r}, err={r.stderr[:300]!r}")

    # проводка в потоке скрипта: канал инстанса до print-config, пробы и
    # прогрев — по PROBE_URL, замок — на связь инстанса
    take_at = txt.find('STAND_CONN="$INST_CONN" stand_lock_py take')
    launch_at = txt.find('launch_client "$CARG"')
    transfer_at = txt.find('STAND_CONN="$INST_CONN" stand_lock_py transfer')
    release_at = txt.find('STAND_CONN="$INST_CONN" stand_lock_py release')
    stop_at = txt.find("MODE == stop")
    _lib.check("Т5: проводка take→launch→transfer на связи инстанса",
               0 < take_at < launch_at < transfer_at,
               f"take={take_at}, launch={launch_at}, transfer={transfer_at}")
    _lib.check("Т5: release на связи инстанса внутри stop-ветки",
               stop_at != -1 and release_at > stop_at,
               f"stop={stop_at}, release={release_at}")
    probe_at = txt.find("PROBE_URL=\"$URL\"")
    chan_at = txt.find('CHANNEL="$INST_CHANNEL"')
    pc_at = txt.find("MODE == print_config")
    _lib.check("Т5: канал инстанса применяется до print-config",
               0 < chan_at < pc_at, f"chan={chan_at}, print={pc_at}")
    _lib.check("Т5: client_alive и прогрев бьют в PROBE_URL, не в общий URL",
               probe_at != -1
               and txt.count('python3 - "$PROBE_URL"') >= 2
               and 'python3 - "$URL" <<' not in txt[txt.index("client_alive()"):],
               f"probe={probe_at}, probe_calls={txt.count('python3 - \"$PROBE_URL\"')}")
    _lib.check("Т5: связь инстанса идёт в CONN, mono-блок сохранён",
               'if [[ $INSTANCE_SET -eq 1 ]]; then\n\tCONN="$INST_CONN"' in txt
               and "resolve_infobase_connection" in txt,
               "инстанс-ветка CONN или mono-резолв не найдены")
    _lib.check("T1: дисплей — аренда display_lease.py с ключом и explicit",
               'CLAIM_CMD=(python3 "$LEASE_PY" claim --root "$ROOT" --key "$IHASH"' in txt
               and '--explicit' in txt
               and 'CHILD_ENV+=(DISPLAY=":$DISPLAY_NUM")' in txt,
               "ветка аренды дисплея не найдена")
    _lib.check("T1: невидимый дефолт Linux — HEADLESS=1 при DBMODE=proxy",
               'if [[ "$DBMODE" == "proxy" ]]; then' in txt
               and 'HEADLESS=1' in txt
               and 'DISPLAY_NUM="97"' not in txt,
               "дефолт HEADLESS или остаток :97 не найдены")
    _lib.check("T1: --visible берёт адрес из contour.local.json",
               'python3 "$LEASE_PY" visible --root "$ROOT"' in txt,
               "видимая ветка не найдена")

    # 9. Т6 flock-арбитраж порта: полный прогон скрипта с мок-прокси
    #    (fake HOME: venv/bin/python → http-сервер на $PORT). Чужой на
    #    желаемом порту → первый свободный + url в contour.local.json;
    #    гонка двух стартов одного проекта — ровно ОДИН прокси на
    #    фактическом порту (ожидающий переиспользует победителя); свой
    #    живой прокси переиспользуется; чужой процесс не усыновляется.
    #    Порты WP/FP — динамически свободная пара (машина может держать
    #    стенды на 6003 и соседних). Точка остановки прогона — отказ
    #    «клиент/связь не найден» ПОСЛЕ подъёма прокси: rc≠0 ожидаем,
    #    проверяется подъём и фиксация порта.
    import socket as _socket
    import fcntl as _fcntl

    def free_port():
        s = _socket.socket()
        s.bind(("127.0.0.1", 0))
        p = s.getsockname()[1]
        s.close()
        return p

    def pair_ports():
        # WP и FP=WP+1 (сценарий тикета «чужой на 6003 → 6004»), оба без слушателей
        for _ in range(50):
            wp = free_port()
            fp = wp + 1
            r = subprocess.run(
                ["bash", "-c", f"ss -tln | grep -qE ':{wp} |:{fp} '"],
                capture_output=True)
            if r.returncode != 0:
                return wp, fp
        raise RuntimeError("нет свободной пары портов")

    WP, FP = pair_ports()

    def contour_with_url(root):
        root.mkdir(parents=True, exist_ok=True)
        (root / ".dsh" / "1c").mkdir(parents=True, exist_ok=True)
        (root / "tools" / "mcp").mkdir(parents=True, exist_ok=True)
        (root / ".dsh" / "1c" / "contour.json").write_text(
            f'{{"1c_db": {{"epf_path": "tools/mcp/Mock.epf",'
            f' "url": "http://127.0.0.1:{WP}/mcp"}}}}',
            encoding="utf-8")
        (root / "tools" / "mcp" / "Mock.epf").write_text("mock", encoding="utf-8")

    mock = tmp / "mock_proxy.py"
    mock.write_text(
        "import json, os, sys\n"
        "from http.server import BaseHTTPRequestHandler, HTTPServer\n"
        "SMART = '--smart' in sys.argv\n"
        "class H(BaseHTTPRequestHandler):\n"
        "    def _ok(self):\n"
        "        self.send_response(200)\n"
        "        self.send_header('Content-Type', 'application/json')\n"
        "        self.end_headers()\n"
        "        self.wfile.write(b'{}')\n"
        "    def do_GET(self):\n"
        "        self._ok()\n"
        "    def do_POST(self):\n"
        "        if SMART:\n"
        "            try:\n"
        "                payload = json.loads(self.rfile.read(int(self.headers['Content-Length'])))\n"
        "            except Exception:\n"
        "                payload = {}\n"
        "            if payload.get('method') == 'tools/call':\n"
        "                body = json.dumps({'result': {'structuredContent':"
        " {'success': True, 'data': 42}}}).encode()\n"
        "                self.send_response(200)\n"
        "                self.send_header('Content-Type', 'application/json')\n"
        "                self.send_header('Content-Length', str(len(body)))\n"
        "                self.end_headers()\n"
        "                self.wfile.write(body)\n"
        "                return\n"
        "        self._ok()\n"
        "    def log_message(self, *a):\n"
        "        pass\n"
        "HTTPServer(('127.0.0.1', int(os.environ['PORT'])), H).serve_forever()\n",
        encoding="utf-8")
    fhome = tmp / "fhome"
    vbin = fhome / ".local" / "venvs" / "1c-mcp-proxy" / "bin"
    vbin.mkdir(parents=True, exist_ok=True)
    (vbin / "python").write_text(f"#!/bin/sh\nexec python3 {mock} \"$@\"\n",
                                 encoding="utf-8")
    (vbin / "python").chmod(0o755)
    toolkit = tmp / "toolkit"
    (toolkit / "onec_mcp_toolkit_proxy").mkdir(parents=True, exist_ok=True)
    env6 = dict(os.environ)
    env6["HOME"] = str(fhome)
    env6["ONEC_MCP_TOOLKIT_DIR"] = str(toolkit)
    # Полный старт доходит до фазы клиента, а настоящего клиента в тесте нет:
    # без короткого дедлайна стартер ждёт подключения 420 с и упирается в
    # timeout run6 (краснота при свободных дисплеях). Дедлайн даёт rc 1;
    # проверки подъёма прокси/порта идут до клиент-фазы и от неё не зависят.
    env6["WAIT_DEADLINE"] = "5"

    def run6(root, *args, timeout=120, env=None):
        return subprocess.run(
            ["bash", str(SCRIPT), str(root), *args],
            capture_output=True, text=True, env=env or env6, timeout=timeout)

    def root_hash(root):
        import hashlib
        return hashlib.sha1(str(root.resolve()).encode()).hexdigest()[:8]

    def mock_procs():
        r = subprocess.run(
            ["pgrep", "-f", f"{tmp.name}/mock_proxy.py"],
            capture_output=True, text=True)
        return [ln for ln in r.stdout.split() if ln]

    def kill_mocks():
        subprocess.run(["pkill", "-f", f"{tmp.name}/mock_proxy.py"],
                       capture_output=True)
        for _ in range(30):
            if not mock_procs():
                break
            time.sleep(0.2)

    def port_responds(port):
        return subprocess.run(
            ["bash", "-c",
             f"curl -so /dev/null --max-time 2 http://127.0.0.1:{port}/mcp"],
            capture_output=True).returncode == 0

    def local_url(root):
        p = root / ".dsh" / "1c" / "contour.local.json"
        try:
            return (json_loads(p)).get("1c_db", {}).get("url")
        except Exception:
            return None

    def json_loads(p):
        import json as _json
        return _json.loads(p.read_text(encoding="utf-8"))

    def lock_free(root):
        # flock на pid-файле прокси: замок держит живой прокси (fd наследован)
        h = root_hash(root)
        f = open(f"/tmp/1c-mcp-proxy-{h}.pid", "a+b")
        try:
            _fcntl.flock(f, _fcntl.LOCK_EX | _fcntl.LOCK_NB)
            _fcntl.flock(f, _fcntl.LOCK_UN)
            return True
        except OSError:
            return False
        finally:
            f.close()

    def stdout_urls(out):
        return [ln.split(": ", 1)[1].split(" (pid")[0]
                for ln in out.splitlines()
                if ln.startswith("✓ прокси отвечает")]

    cleanup_pids = []
    holders = []
    lockers = []
    # Корни стендов, поднятых полным стартом: уборка — штатным --stop
    # (клиент, WM, Xvfb-аренда, прокси), иначе прогон оставляет ресурсы.
    stands = []
    try:
        # ── критерий 1: чужой на желаемом → первый свободный + local;
        # PROBE_URL пересчитан: без пересчёта «уже отвечает» поймал бы
        # умного чужого на желаемом порту (42 на execute_code)
        rt = tmp / "t6"
        contour_with_url(rt)
        stands.append(rt)
        # spec: docs/plans/tree-base-isolation.md, «Контур» — локальная
        # файловая база дерева без маркера: контур test печатается при
        # подъёме одной строкой с источником.
        (rt / "v8project.local.yaml").write_text(
            'infobases:\n  origin:\n    connection: File=build/ib\n',
            encoding="utf-8")
        holder = subprocess.Popen(
            [sys.executable, str(mock), "--smart"],
            env={**env6, "PORT": str(WP)},
            stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        holders.append(holder)
        cleanup_pids.append(rt)
        for _ in range(50):
            if port_responds(WP):
                break
            time.sleep(0.1)
        r = run6(rt)
        _lib.check(f"Т6: чужой на {WP} — стенд поднялся на {FP}",
                   f":{FP}/mcp" in r.stdout and port_responds(FP)
                   and r.returncode != 0
                   and "уже отвечает" not in r.stdout,
                   f"rc={r.returncode}, out={r.stdout[-400:]!r}, err={r.stderr[-200:]!r}")
        _lib.check("spec: docs/plans/tree-base-isolation.md, «Контур» — "
                   "подъём печатает контур test (источник locality) "
                   "для локальной базы без маркера",
                   "контур: test (источник locality)" in r.stdout,
                   f"out={r.stdout[-500:]!r}")
        _lib.check("Т6: фактический url и желаемый — в contour.local.json",
                   local_url(rt) == f"http://127.0.0.1:{FP}/mcp"
                   and json_loads(rt / ".dsh" / "1c" / "contour.local.json")
                   ["1c_db"].get("desired_url") == f"http://127.0.0.1:{WP}/mcp",
                   f"local={local_url(rt)!r}")
        # Т1: факт несёт идентичность дерева, реестр — владельца порта
        local = json_loads(rt / ".dsh" / "1c" / "contour.local.json")
        _lib.check("Т1: local несёт root — realpath корня дерева",
                   local["1c_db"].get("root") == str(rt.resolve()),
                   f"root={local['1c_db'].get('root')!r}")
        reg_path = Path(os.environ["DSH_1C_STATE_DIR"]) / "proxies" / f"{FP}.json"
        reg = json_loads(reg_path) if reg_path.is_file() else {}
        reg_pid = reg.get("pid")
        _lib.check("Т1: реестр владельцев: root, treeKey, живой pid, url",
                   reg.get("root") == str(rt.resolve())
                   and reg.get("treeKey") == root_hash(rt)
                   and reg.get("url") == f"http://127.0.0.1:{FP}/mcp"
                   and isinstance(reg_pid, int) and os.kill(reg_pid, 0) is None,
                   f"реестр={reg!r}")
        _lib.check("Т1: замок держит живой прокси (fd наследован pidfile)",
                   not lock_free(rt),
                   f"pidfile=/tmp/1c-mcp-proxy-{root_hash(rt)}.pid")

        # ── P1-2 панели: усыновление чужого запрещено — живой посторонний
        # pid в pidfile + чужой ответчик на желаемом: стенд обязан подняться
        # на FP со своим pid, а посторонний пережить --stop
        kill_mocks()  # мок критерия 1 занимает FP — усыновление уехало бы на FP+1
        # Т1: запись реестра живёт, пока жив её прокси; мёртвый pid — не владелец
        owner_of = getattr(cp, "proxy_owner", None)
        owner = owner_of(FP) if owner_of is not None else "proxy_owner нет"
        _lib.check("Т1: запись с мёртвым pid владельцем не считается",
                   owner is None, f"owner={owner!r}")
        rt_u = tmp / "t6u"
        contour_with_url(rt_u)
        stands.append(rt_u)
        orphan = subprocess.Popen(["sleep", "60"])
        h2 = subprocess.Popen(
            [sys.executable, str(mock), "--smart"],
            env={**env6, "PORT": str(WP)},
            stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        holders.append(h2)
        for _ in range(50):
            if port_responds(WP):
                break
            time.sleep(0.1)
        # pidfile по месту скрипта: /tmp/1c-mcp-proxy-<HASH>.pid
        pf = Path(f"/tmp/1c-mcp-proxy-{root_hash(rt_u)}.pid")
        pf.write_text(f"{orphan.pid}\n", encoding="utf-8")
        ru = run6(rt_u)
        mock_pids = mock_procs()
        _lib.check("Т6: чужой pid в pidfile не усыновляется — свой прокси на FP",
                   f":{FP}/mcp" in ru.stdout and local_url(rt_u) == f"http://127.0.0.1:{FP}/mcp"
                   and orphan.poll() is None,
                   f"rc={ru.returncode}, out={ru.stdout[-300:]!r}")
        reg_u = json_loads(reg_path) if reg_path.is_file() else {}
        _lib.check("Т1: старт дерева перезаписал владельца своего порта",
                   reg_u.get("root") == str(rt_u.resolve()),
                   f"реестр={reg_u!r}")
        _lib.check("Т1: запись реестра своего порта существует до --stop",
                   reg_path.is_file(), f"реестр={reg_path}")
        rs = run6(rt_u, "--stop")
        _lib.check("Т6: --stop погасил свой прокси и не тронул посторонний pid",
                   orphan.poll() is None and not port_responds(FP)
                   and port_responds(WP),
                   f"rc={rs.returncode}, out={rs.stdout[-200:]!r}, err={rs.stderr[-200:]!r}")
        _lib.check("Т1: --stop удалил запись реестра своего порта",
                   not reg_path.is_file(), f"реестр={reg_path}")
        orphan.kill()
        orphan.wait()
        holders.remove(h2)
        h2.kill()
        h2.wait()
        kill_mocks()  # WP свободен для сценария переиспользования

        # ── критерий 3: свой живой прокси переиспользуется (инвариант:
        # зелёный до и после) — тот же порт, процессов не прибавилось
        rt2 = tmp / "t6b"
        contour_with_url(rt2)
        stands.append(rt2)
        cleanup_pids.append(rt2)
        r1 = run6(rt2)
        n1 = len(mock_procs())
        url1 = stdout_urls(r1.stdout)
        r2 = run6(rt2)
        url2 = stdout_urls(r2.stdout)
        _lib.check("Т6: свой живой прокси переиспользуется — тот же порт, без роста",
                   len(mock_procs()) == n1 and url1 == url2 and url2
                   and f":{WP}/mcp" in url2[0]
                   and r2.returncode in (0, 2),
                   f"rc1={r1.returncode}, rc2={r2.returncode}, "
                   f"n1={n1}, n2={len(mock_procs())}, urls={url1}/{url2}")
        # Т1: --stop-proxy — второй путь остановки прокси, запись тоже снимается
        reg_wp = Path(os.environ["DSH_1C_STATE_DIR"]) / "proxies" / f"{WP}.json"
        rs2 = run6(rt2, "--stop-proxy")
        _lib.check("Т1: --stop-proxy удалил запись реестра своего порта",
                   rs2.returncode == 0 and not reg_wp.is_file(),
                   f"rc={rs2.returncode}, out={rs2.stdout[-200:]!r}, "
                   f"реестр={reg_wp}")

        # ── критерий 2: гонка двух стартов ОДНОГО проекта при чужом на
        # желаемом — ровно один прокси на FP, оба старта смотрят на него;
        # на базовом дереве оба бьются в WP и второй не получает FP
        rt3 = tmp / "t6c"
        contour_with_url(rt3)
        stands.append(rt3)
        cleanup_pids.append(rt3)
        kill_mocks()
        # чужой на желаемом — НЕ mock_proxy.py (иначе попал бы в счёт прокси)
        holder200 = tmp / "holder_200.py"
        holder200.write_text(mock.read_text(encoding="utf-8").replace("mock_proxy", "holder_200"), encoding="utf-8")
        h3 = subprocess.Popen(
            [sys.executable, str(holder200)],
            env={**env6, "PORT": str(WP)},
            stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        holders.append(h3)
        for _ in range(50):
            if port_responds(WP):
                break
            time.sleep(0.1)
        ps = [subprocess.Popen(
            ["bash", str(SCRIPT), str(rt3)],
            stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, env=env6)
            for _ in range(2)]
        outs = [p.communicate(timeout=180) for p in ps]
        rcs = [p.returncode for p in ps]
        urls3 = [u for out, _ in outs for u in stdout_urls(out)]
        _lib.check(f"Т6: гонка — ровно один прокси на {FP}, оба старта на нём",
                   len(mock_procs()) == 1 and len(urls3) == 2
                   and all(f":{FP}/mcp" in u for u in urls3),
                   f"rcs={rcs}, urls={urls3}, n={len(mock_procs())}, "
                   f"err={[e[-150:] for _, e in outs]}")
        _lib.check("Т6: local после гонки несёт фактический url",
                   local_url(rt3) == f"http://127.0.0.1:{FP}/mcp",
                   f"local={local_url(rt3)!r}")

        # ── mono-инвариант print-config: local читается поверх contour,
        # пока желаемый не разошёлся
        r = run6(rt, "--print-config")
        fields = r.stdout.split()
        _lib.check("Т6: print-config показывает фактический порт из local",
                   r.returncode == 0 and fields[1] == str(FP),
                   f"rc={r.returncode}, fields={fields}")
        # смена желаемого оператором снимает дрейф: local (desired_url=WP)
        # больше не совпадает с новым желаемым TP → порт из contour
        TP = free_port()
        (rt / ".dsh" / "1c" / "contour.json").write_text(
            f'{{"1c_db": {{"epf_path": "tools/mcp/Mock.epf",'
            f' "url": "http://127.0.0.1:{TP}/mcp"}}}}',
            encoding="utf-8")
        r = run6(rt, "--print-config")
        fields = r.stdout.split()
        _lib.check("Т6: смена желаемого url в contour снимает дрейф local",
                   r.returncode == 0 and fields[1] == str(TP),
                   f"fields={fields}")

        # Т1: local чужого дерева порт не задаёт: root не совпал — берём
        # желаемый url из contour.json (то же правило, что в actual_db_url)
        PW, PX = free_port(), free_port()
        rootW = tmp / "treeW"
        (rootW / ".dsh" / "1c").mkdir(parents=True)
        (rootW / ".dsh" / "1c" / "contour.json").write_text(json.dumps(
            {"1c_db": {"url": f"http://127.0.0.1:{PW}/mcp"}}), encoding="utf-8")
        (rootW / ".dsh" / "1c" / "contour.local.json").write_text(json.dumps(
            {"1c_db": {"url": f"http://127.0.0.1:{PX}/mcp",
                       "desired_url": f"http://127.0.0.1:{PW}/mcp",
                       "root": str((tmp / "other-tree").resolve())}}),
            encoding="utf-8")
        rw = run6(rootW, "--print-config")
        fields = rw.stdout.split()
        _lib.check("Т1: local чужого дерева не задаёт порт — желаемый из contour",
                   rw.returncode == 0 and fields[1] == str(PW),
                   f"fields={fields}")

        # ── Т1: владение портом. Добивание владельца по ss и усыновление
        # spec: docs/plans/tree-base-isolation.md, «Готово» 1 — чужой стенд
        # (реестр называет другое дерево) не гасим и pid не усыновляем.
        # pid — только для своего дерева: реестр с root == ROOT и живым pid
        # либо pid владельца совпал с живым собственным pidfile.
        # Стенд дерева-соседа выглядит как прокси тулкита (путь в cmdline),
        # иначе ss-ветка его не видит и сценарий не воспроизводится.
        def free_distinct(*used):
            while True:
                p = free_port()
                if p not in used:
                    return p

        atk = tmp / "atoolkit" / "onec_mcp_toolkit_proxy"
        atk.mkdir(parents=True)
        toolkit_mock = atk / "mock_proxy.py"
        toolkit_mock.write_text(mock.read_text(encoding="utf-8"), encoding="utf-8")

        def start_holder(port):
            proc = subprocess.Popen(
                [sys.executable, str(toolkit_mock)],
                env={**env6, "PORT": str(port)},
                stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
            holders.append(proc)
            for _ in range(50):
                if port_responds(port):
                    break
                time.sleep(0.1)
            return proc

        # (а) --stop дерева B не гасит живой прокси-мок дерева A
        PH = free_distinct(WP, FP)
        holderA = start_holder(PH)
        rootA = tmp / "treeA"
        rootA.mkdir()
        reg_a = Path(os.environ["DSH_1C_STATE_DIR"]) / "proxies" / f"{PH}.json"
        reg_a.write_text(json.dumps({
            "root": str(rootA.resolve()), "treeKey": root_hash(rootA),
            "pid": holderA.pid, "url": f"http://127.0.0.1:{PH}/mcp"}),
            encoding="utf-8")
        rootB = tmp / "treeB"
        (rootB / ".dsh" / "1c").mkdir(parents=True)
        (rootB / ".dsh" / "1c" / "contour.json").write_text(json.dumps(
            {"1c_db": {"url": f"http://127.0.0.1:{PH}/mcp"}}), encoding="utf-8")
        rb = run6(rootB, "--stop")
        _lib.check("Т1: --stop в дереве B не гасит живой стенд дерева A",
                   holderA.poll() is None and port_responds(PH)
                   and reg_a.is_file(), f"rc={rb.returncode}, "
                   f"out={rb.stdout[-200:]!r}, err={rb.stderr[-300:]!r}")
        _lib.check("Т1: отказ называет чужое дерево и не чинит реестр",
                   "чужой стенд" in rb.stderr
                   and str(rootA.resolve()) in rb.stderr
                   and json_loads(reg_a)["root"] == str(rootA.resolve()),
                   f"err={rb.stderr[-300:]!r}")

        # (б) старт дерева E не усыновляет pid чужого стенда в свой pidfile:
        # local дерева E указывает на порт живого стенда F, свой pidfile
        # занят (живой pid, не владелец порта) — доказательства владения нет
        PH2 = free_distinct(WP, FP, PH)
        holderF = start_holder(PH2)
        rootE = tmp / "treeE"
        (rootE / ".dsh" / "1c").mkdir(parents=True)
        (rootE / ".dsh" / "1c" / "contour.json").write_text(json.dumps(
            {"1c_db": {"epf_path": "tools/mcp/Mock.epf",
                       "url": f"http://127.0.0.1:{PH2}/mcp"}}), encoding="utf-8")
        (rootE / "tools" / "mcp").mkdir(parents=True)
        (rootE / "tools" / "mcp" / "Mock.epf").write_text("mock", encoding="utf-8")
        (rootE / ".dsh" / "1c" / "contour.local.json").write_text(json.dumps(
            {"1c_db": {"url": f"http://127.0.0.1:{PH2}/mcp",
                       "desired_url": f"http://127.0.0.1:{PH2}/mcp",
                       "root": str(rootE.resolve())}}), encoding="utf-8")
        reg_f = Path(os.environ["DSH_1C_STATE_DIR"]) / "proxies" / f"{PH2}.json"
        rootF = tmp / "treeF"
        rootF.mkdir()
        reg_f.write_text(json.dumps({
            "root": str(rootF.resolve()), "treeKey": root_hash(rootF),
            "pid": holderF.pid, "url": f"http://127.0.0.1:{PH2}/mcp"}),
            encoding="utf-8")
        pf_e = Path(f"/tmp/1c-mcp-proxy-{root_hash(rootE)}.pid")
        locker = subprocess.Popen(
            [sys.executable, "-c",
             "import fcntl,sys,time; f=open(sys.argv[1],'a+b'); "
             "fcntl.flock(f,fcntl.LOCK_EX); print('locked',flush=True); "
             "time.sleep(120)", str(pf_e)],
            stdout=subprocess.PIPE, text=True)
        lockers.append(locker)
        locker.stdout.readline()
        pf_e.write_text(f"{locker.pid}\n", encoding="utf-8")
        re_start = run6(rootE)
        _lib.check("Т1: старт не усыновляет pid чужого стенда в свой pidfile",
                   pf_e.read_text(encoding="utf-8").strip() == str(locker.pid)
                   and holderF.poll() is None,
                   f"rc={re_start.returncode}, pidfile={pf_e.read_text()!r}, "
                   f"out={re_start.stdout[-300:]!r}, err={re_start.stderr[-300:]!r}")
        _lib.check("Т1: старт назвал чужое дерево и отказал",
                   re_start.returncode == 1 and "чужой стенд" in re_start.stderr
                   and str(rootF.resolve()) in re_start.stderr,
                   f"rc={re_start.returncode}, err={re_start.stderr[-300:]!r}")

        # 10. Г4 тикета 03: --status делегирует сборке и отказывает по
        #    правилу адреса — ворктри без действительного факта и годного
        #    db-share получает exit 2 с корнем и командой подъёма; свой факт
        #    снимает отказ.
        status_env = dict(os.environ,
                          DSH_1C_STATE_DIR=str(tmp / "status-state"),
                          HOME=str(tmp / "status-home"))
        status_env.pop("ONEC_DB_URL", None)
        status_wt = tmp / "status-wt"
        status_wt.mkdir()
        (status_wt / ".dsh" / "1c").mkdir(parents=True)
        (status_wt / "v8project.yaml").write_text("имя: demo\n", encoding="utf-8")
        status_port = free_port()
        (status_wt / ".dsh" / "1c" / "contour.json").write_text(
            json.dumps({"1c_db": {
                "url": f"http://127.0.0.1:{status_port}/mcp"}}),
            encoding="utf-8")
        (status_wt / ".git").write_text("gitdir: worktree\n", encoding="utf-8")
        rst = subprocess.run(
            ["bash", str(SCRIPT), str(status_wt), "--status"],
            capture_output=True, text=True, env=status_env, timeout=120)
        _lib.check(
            "Г4: --status в ворктри без факта и db-share — exit 2 с "
            "причиной, realpath корня и командой подъёма",
            rst.returncode == 2
            and "ворктри без своего стенда и без db-share" in rst.stderr
            and str(status_wt.resolve()) in rst.stderr
            and 'bash "$DSH_1C_ROOT/scripts/start_1c_db.sh"' in rst.stderr
            and f'start_1c_db.sh" {status_wt.resolve()}' in rst.stderr,
            f"rc={rst.returncode}, out={(rst.stdout + rst.stderr)[:700]!r}")
        fact_root = tmp / "status-fact"
        fact_root.mkdir()
        (fact_root / ".dsh" / "1c").mkdir(parents=True)
        (fact_root / "v8project.yaml").write_text("имя: demo\n", encoding="utf-8")
        fact_desired = free_port()
        fact_port = free_port()
        (fact_root / ".dsh" / "1c" / "contour.json").write_text(
            json.dumps({"1c_db": {
                "url": f"http://127.0.0.1:{fact_desired}/mcp"}}),
            encoding="utf-8")
        (fact_root / ".git").write_text("gitdir: worktree\n", encoding="utf-8")
        (fact_root / ".dsh" / "1c" / "contour.local.json").write_text(
            json.dumps({"1c_db": {
                "url": f"http://127.0.0.1:{fact_port}/mcp",
                "desired_url": f"http://127.0.0.1:{fact_desired}/mcp",
                "root": str(fact_root.resolve())}}), encoding="utf-8")
        rsf = subprocess.run(
            ["bash", str(SCRIPT), str(fact_root), "--status"],
            capture_output=True, text=True, env=status_env, timeout=120)
        _lib.check(
            "Г4: --status в ворктри со своим действительным фактом — rc 0 "
            "и фактический адрес",
            rsf.returncode == 0
            and f"url: http://127.0.0.1:{fact_port}/mcp" in rsf.stdout,
            f"rc={rsf.returncode}, out={(rsf.stdout + rsf.stderr)[:700]!r}")
    finally:
        # Ресурсы стенда гасит тот же стартер, что их поднял: --stop снимает
        # клиента, WM, аренду Xvfb и прокси. Без этого после теста оставались
        # Xvfb/xfwm4 (и клиент, если успел подняться). Сбой уборки печатается,
        # но не подменяет исключение прогона: иначе он маскировал бы провал
        # проверок исходным стеком уборки.
        _lib.stop_stands(SCRIPT, [(root, ()) for root in stands], env=env6)
        kill_mocks()
        for proc in lockers:
            proc.kill()
        for proc in lockers:
            proc.wait()
        for proc in holders:
            proc.kill()
        for proc in holders:
            proc.wait()
        # подчистка pid-файлов арбитража тестовых корней
        for root in cleanup_pids:
            Path(f"/tmp/1c-mcp-proxy-{root_hash(root)}.pid").unlink(missing_ok=True)

finally:
    import shutil
    shutil.rmtree(tmp, ignore_errors=True)
sys.exit(_lib.summary())
