"""Базовый e2e-набор приёмки контура 1С на DSH.

Проверяет живой канал 1c-db по канону скилла 1c-db-data: живость прокси и
канала, прогрев словаря с токенами анонимизации, число без токена, структура
метаданных, валидатор навигационных ссылок. Только чтение — данные в базу
не пишутся, свип после прогона находит ноль остатков.

Граница набора: позитивный roundtrip ссылки (get_link_of_object →
get_object_by_link по реальному объекту) остаётся в ручном приёмочном наборе —
UUID недоступен языку запросов, добыча его тянет execute_code. Здесь
проверяется детерминированная часть контракта ссылок: e1cib-формат и отказ
на некорректный ввод.

Соло-режим GUI: GUI-тест и клиент 1c-db на файловой базе не уживаются —
модуль с фикстурой `solo_base` (плагин `1c_onec_db`) идёт соло и несёт
маркер `e2e_solo`, поэтому GUI-тесты живут отдельным файлом набора, а этот
API-набор остаётся сессионным. Пример `tests/e2e/test_gui_solo.py`:

    def test_gui_opens_list(testpilot, solo_base):
        testpilot.execute_command(command="e1cib/list/Справочник.Контрагенты")
        форма = testpilot.find_object(cls="ManagedForm", timeout=30)
        # «открылось» = наблюдаемая реакция, а не код возврата
        assert форма.get_context(result_mode="full"), "форма списка пуста на контекст"
"""
import importlib.util
import json
import os
import pathlib
import re
import shlex
import subprocess
import urllib.error
import urllib.parse
import urllib.request

import pytest


# ── Канал 1c-db: адрес правилом дерева, самоподъём ──
# Тесты читают живой канал через REST-фолбэк прокси и не пишут данные в базу.
# Адрес разрешает общее правило контура ($DSH_1C_ROOT/scripts/contour_paths.py):
# ворктри без действительного факта своего дерева и без годного db-share
# отказывает до подъёма стенда. Фикстура поднимает канал, если стенд молчит
# или пришёл без анонимизации: целевое состояние — токенизированный канал,
# всегда и независимо от окружения вызвавшего. Импортов из conftest нет —
# набор встаёт и в проект со своим conftest.


def _find_root() -> pathlib.Path:
    here = pathlib.Path(__file__).resolve().parent
    for cand in (here, *here.parents):
        if (cand / "v8project.yaml").is_file() or (cand / ".dsh" / "1c").is_dir():
            return cand
    raise RuntimeError("корень проекта контура не найден (нет v8project.yaml и .dsh/1c)")


ROOT = _find_root()


def _contour_script(name: str) -> pathlib.Path:
    """Скрипт контура из пакета: $DSH_1C_ROOT/scripts/<name>."""
    return pathlib.Path(os.environ.get("DSH_1C_ROOT", "")) / "scripts" / name


def _contour_paths():
    """Общий слой контура из пакета: $DSH_1C_ROOT/scripts/contour_paths.py.

    Без DSH_1C_ROOT адрес не разрешается: сырой вход проекта не читается.
    """
    root = os.environ.get("DSH_1C_ROOT", "")
    if not root:
        pytest.fail(
            "DSH_1C_ROOT не задан — шаблон разрешает адрес 1c-db правилом "
            "контура ($DSH_1C_ROOT/scripts/contour_paths.py), а не сырым "
            "входом проекта; запусти прогон из сессии DSH с плагином контура")
    path = pathlib.Path(root) / "scripts" / "contour_paths.py"
    if not path.is_file():
        pytest.fail(f"в DSH_1C_ROOT={root} нет scripts/contour_paths.py — "
                    "переменная должна указывать на корень пакета контура")
    spec = importlib.util.spec_from_file_location("_e2e_contour_paths", path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def _address() -> dict:
    """Разрешённый адрес: origin, эффективный канал и корень подъёма.

    Корень подъёма — дерево-владелец адреса: своё дерево для own/desired,
    `owner` из решения правила для годного db-share. Стенд ворктри при
    адресе владельца не поднимается.
    """
    cp = _contour_paths()
    decision = cp.resolve_db(ROOT)
    if decision.get("kind") == "skip":
        root_real = str(ROOT.resolve())
        command = ('bash "$DSH_1C_ROOT/scripts/start_1c_db.sh" '
                   f"{shlex.quote(root_real)}")
        pytest.fail(
            f"адрес 1c-db не разрешён для {root_real}: "
            f"{decision.get('reason') or 'адрес не разрешён'}\n"
            f"  подними стенд своего дерева: {command}")
    if decision.get("kind") == "share":
        owner = decision.get("owner")
        if not owner or not pathlib.Path(owner).is_dir():
            pytest.fail(
                f"адрес 1c-db из db-share не указывает на существующего "
                f"владельца ({owner or 'владелец не назван'}) — поднимать "
                "стенд ворктри нельзя")
        raise_root = pathlib.Path(owner)
    else:
        raise_root = ROOT
    split = urllib.parse.urlsplit(cp.db_effective_url(decision))
    return {
        "origin": f"{split.scheme}://{split.netloc}",
        "channel": cp.db_effective_channel(decision),
        "root": raise_root,
    }


def _rest(address: dict, path: str) -> str:
    """REST-адрес с эффективным каналом разрешённого адреса."""
    split = urllib.parse.urlsplit(f"{address['origin']}{path}")
    pairs = [(key, value) for key, value in
             urllib.parse.parse_qsl(split.query, keep_blank_values=True)
             if key != "channel"]
    pairs.append(("channel", address["channel"]))
    return urllib.parse.urlunsplit(
        (split.scheme, split.netloc, split.path,
         urllib.parse.urlencode(pairs), split.fragment))


def http_json(url: str, payload=None, timeout: int = 180):
    data = None if payload is None else json.dumps(payload).encode("utf-8")
    req = urllib.request.Request(url, data=data,
                                 headers={"Content-Type": "application/json"})
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            return resp.status, json.loads(resp.read().decode("utf-8"))
    except urllib.error.HTTPError as err:
        body = err.read().decode("utf-8", "replace")
        try:
            return err.code, json.loads(body)
        except json.JSONDecodeError:
            return err.code, {"raw": body}


def query(api_url: str, sql: str) -> str:
    status, body = http_json(api_url, {"query": sql})
    assert status == 200, f"HTTP {status}: {body}"
    assert body.get("success"), f"запрос отклонён прокси: {body.get('error')}"
    return body.get("data") or ""


def _alive(address: dict) -> bool:
    try:
        status, _ = http_json(_rest(address, "/health"), timeout=5)
        return status == 200
    except (urllib.error.URLError, OSError, TimeoutError):
        return False


def _anon_on(api_url: str) -> bool:
    probe = query(api_url, 'ВЫБРАТЬ "Иванов Пётр Сергеевич" КАК ПроверкаAnon')
    return "[PER-" in probe


def _raise_channel(root: pathlib.Path) -> None:
    script = _contour_script("start_1c_db.sh")
    if not script.is_file():
        pytest.fail("стенд 1c-db молчит, а $DSH_1C_ROOT/scripts/start_1c_db.sh нет — "
                    "задай DSH_1C_ROOT (корень пакета контура)")
    env = dict(os.environ, CONTOUR_ANON="on")
    subprocess.run(["bash", str(script), str(root), "--stop"],
                   env=env, timeout=120, capture_output=True)
    done = subprocess.run(["bash", str(script), str(root)],
                          env=env, timeout=560, capture_output=True, text=True)
    if done.returncode != 0:
        pytest.fail(f"подъём стенда не удался (exit {done.returncode}): "
                    f"{(done.stdout + done.stderr).strip()[-400:]}")


def _channel_address() -> dict:
    """Разрешённый адрес; молчащий стенд или канал без токенов поднимается."""
    address = _address()
    api = _rest(address, "/api/execute_query")
    if not _alive(address):
        _raise_channel(address["root"])
    elif not _anon_on(api):
        _raise_channel(address["root"])
    assert _anon_on(api), \
        "канал поднят, но пробы персон не токенизируются — анонимизация не включилась"
    return address


@pytest.fixture(scope="module")
def db_address() -> dict:
    """Канал с включённой анонимизацией — на время проб и после них.

    Молчащий стенд или канал без токенов поднимается заново штатным
    headless-подъёмом (CONTOUR_ANON="on" — независимо от окружения
    вызвавшего); в остальных случаях ничего не меняется. Подстройки под
    окружение нет: после модуля канал остаётся поднятым и токенизированным.
    """
    return _channel_address()


@pytest.fixture(scope="module")
def db_api(db_address: dict) -> str:
    return _rest(db_address, "/api/execute_query")


def test_health(db_address: dict):
    status, body = http_json(_rest(db_address, "/health"), timeout=10)
    assert status == 200, f"HTTP {status}: {body}"
    assert body.get("status") == "healthy", body


def test_status_endpoint(db_address: dict):
    status, body = http_json(_rest(db_address, "/1c/status"), timeout=10)
    assert status == 200, f"HTTP {status}: {body}"
    assert body.get("version") == 1, body
    assert "channel" in body, body


def test_warmup_tokens(db_api: str):
    data = query(db_api, "ВЫБРАТЬ ПЕРВЫЕ 5 Наименование ИЗ Справочник.Контрагенты")
    assert data.strip(), "база без Контрагентов — прогрев словаря не проверить"
    # Категория токена зависит от профиля базы (ORG/INN/STR/…); инвариант —
    # «токен, не сырое»: сырое наименование значит, что словарь не готов.
    assert re.search(r"\[[A-Z]+-\d+\]", data), \
        f"представления Контрагентов пришли сырыми (анонимизация выключена?): {data[:200]}"


def test_person_literal_tokenized(db_api: str):
    data = query(db_api, 'ВЫБРАТЬ "Иванов Пётр Сергеевич" КАК ПроверкаAnon')
    assert "[PER-" in data, f"литерал-персона пришла сырой: {data[:200]}"


def test_number_not_tokenized(db_api: str):
    data = query(db_api, "ВЫБРАТЬ 6*7 КАК Проверка")
    last = data.strip().splitlines()[-1].strip() if data.strip() else ""
    assert last == "42", f"число исказилось или токенизировалось: {data[:200]}"


def test_metadata_structure(db_address: dict):
    status, body = http_json(
        _rest(db_address, "/api/get_metadata?filter="
              f"{urllib.parse.quote('Справочник.Контрагенты')}"),
        timeout=60)
    assert status == 200, f"HTTP {status}: {body}"
    assert body.get("success"), f"метаданные не прочитаны: {body.get('error')}"


def test_link_validator_rejects_garbage(db_address: dict):
    status, _ = http_json(_rest(db_address, "/api/get_object_by_link"),
                          {"link": "http://не-ссылка"}, timeout=30)
    assert status == 422, "валидатор пропустил не-e1cib ссылку"
    status, _ = http_json(_rest(db_address, "/api/get_link_of_object"),
                          {"object_description": {"_objectRef": True}}, timeout=30)
    assert status == 422, "валидатор пропустил описание без UUID и типа"
