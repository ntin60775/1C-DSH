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
        testpilot.execute_command(command="e1cib/list/<объект>")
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


def _metadata(address: dict, **params) -> dict:
    """Запрос метаданных через REST-фолбэк прокси с эффективным каналом."""
    query_string = urllib.parse.urlencode(params)
    path = "/api/get_metadata" + (f"?{query_string}" if query_string else "")
    status, body = http_json(_rest(address, path), timeout=60)
    assert status == 200, f"HTTP {status}: {body}"
    assert body.get("success"), f"метаданные не прочитаны: {body.get('error')}"
    return body


_TOON_TABLE_RE = re.compile(
    r'^(?:"((?:[^"\\]|\\.)*)"|([^"\[]*))\[(\d+)\]\{(.*)\}:\s*$')
_TOON_ESCAPES = {"n": "\n", "t": "\t", "r": "\r", "\\": "\\", '"': '"'}
MAX_CATALOGS = 50
MAX_ATTRIBUTES = 200


def _toon_unquote(token: str) -> str:
    """Поле TOON: снять кавычки и обратные слэши; битое поле — ошибка."""
    token = token.strip()
    if not token:
        return ""
    if token[0] != '"':
        if '"' in token:
            raise ValueError(f"TOON: кавычка в поле без обёртки: {token[:80]}")
        return token
    if len(token) < 2 or token[-1] != '"':
        raise ValueError(f"TOON: незакрытая строка: {token[:80]}")
    body, out, i = token[1:-1], [], 0
    while i < len(body):
        char = body[i]
        if char == "\\":
            if i + 1 >= len(body):
                raise ValueError(f"TOON: слэш в конце строки: {token[:80]}")
            escape = body[i + 1]
            if escape not in _TOON_ESCAPES:
                raise ValueError(
                    f"TOON: неизвестная экранированная последовательность \\{escape}: "
                    f"{token[:80]}")
            out.append(_TOON_ESCAPES[escape])
            i += 2
            continue
        if char == '"':
            raise ValueError(f"TOON: неэкранированная кавычка: {token[:80]}")
        out.append(char)
        i += 1
    return "".join(out)


def _toon_fields(text: str) -> list:
    """Поля строки TOON через запятую с учётом кавычек и экранирования."""
    fields, buf, quoted, i = [], [], False, 0
    while i < len(text):
        char = text[i]
        if quoted:
            buf.append(char)
            if char == "\\":
                if i + 1 >= len(text):
                    raise ValueError(f"TOON: слэш в конце строки: {text[:80]}")
                buf.append(text[i + 1])
                i += 2
                continue
            if char == '"':
                quoted = False
            i += 1
            continue
        if char == '"':
            quoted = True
            buf.append(char)
            i += 1
            continue
        if char == ",":
            fields.append(_toon_unquote("".join(buf)))
            buf = []
            i += 1
            continue
        buf.append(char)
        i += 1
    if quoted:
        raise ValueError(f"TOON: незакрытая кавычка: {text[:80]}")
    fields.append(_toon_unquote("".join(buf)))
    return fields


def _parse_toon(text: str) -> dict:
    """Табличные секции TOON: имя → строки-словари; строки не теряются."""
    tables, counts = {}, {}
    header = None
    name = None
    for number, raw in enumerate(text.splitlines(), 1):
        line = raw.rstrip("\r")
        if line.startswith("  "):
            if header is None:
                raise ValueError(
                    f"TOON: строка {number} вне таблицы: {line.strip()[:80]}")
            values = _toon_fields(line.strip())
            if len(values) != len(header):
                raise ValueError(
                    f"TOON: строка {number}: полей {len(values)}, "
                    f"ожидалось {len(header)}: {line.strip()[:80]}")
            tables.setdefault(name, []).append(dict(zip(header, values)))
            continue
        match = _TOON_TABLE_RE.match(line)
        if match:
            if match.group(1) is not None:
                name = _toon_unquote(f'"{match.group(1)}"')
            else:
                name = match.group(2).strip() or "list"
            header = _toon_fields(match.group(4))
            counts[name] = int(match.group(3))
            tables.setdefault(name, [])
            continue
        header = None
        name = None
    for section, expected in counts.items():
        actual = len(tables.get(section, []))
        if actual != expected:
            raise ValueError(
                f"TOON: секция {section}: строк {actual}, в заголовке [{expected}]")
    return tables


def _metadata_payload(data):
    """Разобрать ответ метаданных: JSON или TOON различаются явно."""
    if isinstance(data, (dict, list)):
        return data, "json"
    if not isinstance(data, str):
        raise AssertionError(f"ответ метаданных не строка и не объект: {type(data).__name__}")
    text = data.strip()
    if not text:
        raise AssertionError("пустой ответ метаданных")
    first = text.splitlines()[0].strip()
    if _TOON_TABLE_RE.match(first) or not text.startswith(("{", "[")):
        try:
            return _parse_toon(text), "toon"
        except ValueError as error:
            raise AssertionError(f"ответ метаданных не разобран как TOON: {error}") from error
    try:
        return json.loads(text), "json"
    except json.JSONDecodeError as error:
        raise AssertionError(
            f"ответ метаданных не разобран как JSON: {error}: {text[:200]}") from error


def _list_rows(data) -> list:
    """Строки списка метаданных (TOON-секция list или JSON-массив)."""
    parsed, fmt = _metadata_payload(data)
    if fmt == "toon":
        rows = parsed.get("list")
    else:
        rows = parsed
    if not isinstance(rows, list) or any(not isinstance(row, dict) for row in rows):
        raise AssertionError(f"список метаданных не массив объектов: {str(rows)[:200]}")
    return rows


def _section_rows(data, section: str) -> list:
    """Строки секции объекта (TOON-таблица или JSON-массив в поле объекта)."""
    parsed, fmt = _metadata_payload(data)
    if fmt == "toon":
        if section not in parsed:
            raise AssertionError(f"в TOON-ответе нет секции {section}")
        rows = parsed[section]
    else:
        if not isinstance(parsed, dict) or section not in parsed:
            raise AssertionError(f"в JSON-ответе нет секции {section}")
        rows = parsed[section]
    if not isinstance(rows, list) or any(not isinstance(row, dict) for row in rows):
        raise AssertionError(
            f"секция {section} не массив объектов: {str(rows)[:200]}")
    return rows


def _catalog_names(address: dict) -> list:
    """Имена справочников базы по метаданным, с постраничным обходом."""
    names, offset, seen = [], 0, set()
    while True:
        body = _metadata(address, meta_type="Справочник", limit=1000, offset=offset)
        for row in _list_rows(body.get("data")):
            name = row.get("ПолноеИмя")
            if not isinstance(name, str) or not name:
                raise AssertionError(
                    f"в списке справочников нет ПолноеИмя: {str(row)[:200]}")
            names.append(name)
        if not body.get("has_more"):
            break
        next_offset = body.get("next_offset")
        if isinstance(next_offset, bool) or not isinstance(next_offset, int) \
                or next_offset <= offset:
            raise AssertionError(
                "пагинация get_metadata сломана: has_more=true, "
                f"next_offset={next_offset!r}, offset={offset}")
        if next_offset in seen:
            raise AssertionError(
                f"пагинация get_metadata зациклилась: next_offset={next_offset}")
        seen.add(next_offset)
        offset = next_offset
    return names


def _string_attributes(data) -> list:
    """Строковые реквизиты объекта: обычные первыми, порядок метаданных сохранён."""
    rows = _section_rows(data, "Реквизиты")
    ordered = sorted(rows, key=lambda row: str(row.get("Стандартный", "")).lower() == "true")
    return [row["Имя"] for row in ordered
            if row.get("Имя") and str(row.get("Тип", "")).startswith("Строка")]


def _query_values(data) -> list:
    """Значения запроса «ВЫБРАТЬ ... КАК Значение»: только непустые строки."""
    rows = _list_rows(data)
    values = []
    for row in rows:
        if "Значение" not in row:
            raise AssertionError(f"в ответе запроса нет поля Значение: {str(row)[:200]}")
        value = row["Значение"]
        if not isinstance(value, str):
            raise AssertionError(f"значение строкового реквизита не строка: {value!r}")
        if value:
            values.append(value)
    return values


def _discover_metadata_object(address: dict) -> dict:
    """Найти справочник со строковым реквизитом и непустыми значениями."""
    api = _rest(address, "/api/execute_query")
    try:
        catalogs = _catalog_names(address)
    except AssertionError as error:
        pytest.fail(f"метаданные справочников не разобраны: {error}")
    if not catalogs:
        pytest.fail("в базе нет справочников — выбрать объект для проб метаданных нельзя")
    checked_catalogs = checked_fields = 0
    for full_name in catalogs[:MAX_CATALOGS]:
        checked_catalogs += 1
        try:
            fields = _string_attributes(_metadata(address, filter=full_name).get("data"))
        except AssertionError as error:
            pytest.fail(f"метаданные {full_name} не разобраны: {error}")
        for field in fields:
            if checked_fields >= MAX_ATTRIBUTES:
                pytest.fail(
                    f"перебор реквизитов остановлен после {checked_fields}: "
                    f"справочников проверено {checked_catalogs} из {len(catalogs)}")
            checked_fields += 1
            data = query(
                api,
                f'ВЫБРАТЬ ПЕРВЫЕ 5 {field} КАК Значение ИЗ {full_name} '
                f'ГДЕ {field} <> ""')
            try:
                values = _query_values(data)
            except AssertionError as error:
                pytest.fail(f"ответ запроса по {full_name}.{field} не разобран: {error}")
            if values:
                return {"object": full_name, "field": field, "data": data}
    pytest.fail(
        "не найден справочник со строковым реквизитом и непустыми значениями "
        f"(справочников проверено {checked_catalogs} из {len(catalogs)}, "
        f"строковых реквизитов {checked_fields}, предел {MAX_CATALOGS}/{MAX_ATTRIBUTES})")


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


@pytest.fixture(scope="module")
def metadata_object(db_address: dict) -> dict:
    """Существующий объект базы для проб метаданных и прогрева словаря."""
    return _discover_metadata_object(db_address)


def test_health(db_address: dict):
    status, body = http_json(_rest(db_address, "/health"), timeout=10)
    assert status == 200, f"HTTP {status}: {body}"
    assert body.get("status") == "healthy", body


def test_status_endpoint(db_address: dict):
    status, body = http_json(_rest(db_address, "/1c/status"), timeout=10)
    assert status == 200, f"HTTP {status}: {body}"
    assert body.get("version") == 1, body
    assert "channel" in body, body


def test_warmup_tokens(metadata_object: dict):
    values = _query_values(metadata_object["data"])
    assert values, "непустых значений нет — прогрев словаря не проверить"
    # Категория токена зависит от профиля базы (ORG/INN/STR/…); инвариант —
    # «токен, не сырое»: сырое значение значит, что словарь не готов.
    raw = [value for value in values
           if not re.search(r"\[[A-Z]+-\d+\]", value)]
    assert not raw, \
        (f"значения {metadata_object['field']} справочника "
         f"{metadata_object['object']} пришли сырыми (анонимизация выключена?): "
         f"{raw[:3]}")


def test_person_literal_tokenized(db_api: str):
    data = query(db_api, 'ВЫБРАТЬ "Иванов Пётр Сергеевич" КАК ПроверкаAnon')
    assert "[PER-" in data, f"литерал-персона пришла сырой: {data[:200]}"


def test_number_not_tokenized(db_api: str):
    data = query(db_api, "ВЫБРАТЬ 6*7 КАК Проверка")
    last = data.strip().splitlines()[-1].strip() if data.strip() else ""
    assert last == "42", f"число исказилось или токенизировалось: {data[:200]}"


def test_metadata_structure(db_address: dict, metadata_object: dict):
    name = metadata_object["object"]
    body = _metadata(db_address, filter=name)
    data = body.get("data")
    text = data if isinstance(data, str) else json.dumps(data, ensure_ascii=False)
    assert name in text, f"в структуре метаданных нет объекта {name}: {text[:200]}"


def test_link_validator_rejects_garbage(db_address: dict):
    status, _ = http_json(_rest(db_address, "/api/get_object_by_link"),
                          {"link": "http://не-ссылка"}, timeout=30)
    assert status == 422, "валидатор пропустил не-e1cib ссылку"
    status, _ = http_json(_rest(db_address, "/api/get_link_of_object"),
                          {"object_description": {"_objectRef": True}}, timeout=30)
    assert status == 422, "валидатор пропустил описание без UUID и типа"
