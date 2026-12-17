# T3 — testpilot 1.10: установка, скилл и helper в доставке

Срез: Г1 (пин и установка testpilot), Г4 и Г9 спеки «Обновление
контура 1C-DSH до DSH 0.3.0-rc.2». Профиль DSH, Unica и живой смоук —
не этот тикет.

Блокеры: нет.

## Демо-путь

`scripts/install_testpilot.sh` ставит `1c-testpilot 1.10.0`; в
`skills/1c-testpilot/SKILL.md` версия апстрима `1.10.0`, краткие описания
и `TC1C_MCP_DESCRIPTIONS=full`, фактические новинки 1.10 и граница
PDF-extra; `src/delivery/config.ts` задаёт `TC1C_FORM_DETAILS: 'true'` и
пробрасывает `TC1C_CODE_EPF`; unit-тест доставки зелёный.

## Критерии приёмки

| ID | проверяет | артефакт | проверка | ожидание |
|---|---|---|---|---|
| К3.1 | Г1 | tickets/unica-018-dsh-030/03-evidence/testpilot-version.txt | probe tickets/unica-018-dsh-030/03-evidence/testpilot-version.txt | `scripts/install_testpilot.sh` по умолчанию ставит `v1.10.0`; после запуска установленный пакет имеет версию `1.10.0`; на базе пин `v1.9.2` и версия `1.9.2` |
| К3.2 | Г4 | tickets/unica-018-dsh-030/03-evidence/skill-testpilot.txt | probe tickets/unica-018-dsh-030/03-evidence/skill-testpilot.txt | `skills/1c-testpilot/SKILL.md` называет апстрим `1.10.0`, краткие описания, `TC1C_MCP_DESCRIPTIONS=full`, новые HTML/PDF/сравнение файлов отдельно от 1.9.2, PDF требует `[pdf]` и установщик контура extra `[pdf]` не ставит, обход кнопок остаётся по тегу `v1.10.0`; в артефакте сверка тел релизов `v1.10.0`/`v1.9.2`; линт фронтматтера exit 0; на базе `1.9.2` |
| К3.3 | Г9 | tickets/unica-018-dsh-030/03-evidence/delivery-test.log | probe tickets/unica-018-dsh-030/03-evidence/delivery-test.log | `src/delivery/config.ts` задаёт `TC1C_FORM_DETAILS: 'true'` и пробрасывает `TC1C_CODE_EPF` из окружения хоста; `tests/unit/delivery.spec.ts` проверяет оба поля и отсутствие переменной без окружения; `TC1C_CODE_EXECUTION`, `TC1C_QUERY_EXECUTION`, `TC1C_METADATA`, `TC1C_FUNCTIONS` остаются `false`; `pnpm test`, `pnpm typecheck` exit 0; на базе полей нет |
| К3.4 | Г9 | tickets/unica-018-dsh-030/03-evidence/build.log | probe tickets/unica-018-dsh-030/03-evidence/build.log | Охранник (источник: `README.md`, `docs/dsh-install.md`): `pnpm build` exit 0; `lib/` пересобран из изменённого `src/` |

## Носители

`scripts/install_testpilot.sh`, `skills/1c-testpilot/SKILL.md`,
`src/delivery/config.ts`, `tests/unit/delivery.spec.ts`.

## Не входит

Пины и канон Unica (T2), профиль DSH и живой смоук (T4), установка
extra `[pdf]`, изменение `TC1C_CODE_EXECUTION`/остальных флагов.

## Отчёт прохода

Сделано: дефолт `TESTPILOT_PIN` в `scripts/install_testpilot.sh` — `v1.10.0`;
после запуска установщика установлен `1c-testpilot 1.10.0`; `skills/1c-testpilot/SKILL.md`
описывает апстрим 1.10.0 (краткие описания по умолчанию и
`TC1C_MCP_DESCRIPTIONS=full`, HTML-поля с `Testpilot.epf`, PDF-отчёт с extra
`[pdf]` без установки extra контуром, сравнение файлов) отдельно от 1.9.2,
обход кнопок командной панели через `Client.call` сохранён по тегу `v1.10.0`;
`src/delivery/config.ts` добавляет `TC1C_FORM_DETAILS: 'true'` и пробрасывает
`TC1C_CODE_EPF` из окружения хоста, только когда он задан; четыре флага
исполнения остаются `false`. Доказательства — в `03-evidence/`.

Проверки: `pnpm test` exit 0 (25 файлов, 540 тестов); `pnpm typecheck` exit 0;
`pnpm build` exit 0 (`lib/` содержит helper); линт скиллов и KB `lint --strict`
чисто; `tests/test_unica_versions.py` exit 0; проверка `.forbidden-names.txt`
чисто; установленная версия проверена `importlib.metadata`/`pip show` —
`1.10.0`. Механические гейты паков: паков нет, гейтов ноль.
Расхождений ожидание/факт не было. Краснота новых проверок на базе 1ce929b
показана фактическими прогонами (`delivery-test.log`).

Панель: reviewer-spec → cash-plan-high, high (первая проба — сбой сервера, повторная проба — принять с находками); reviewer-tests → cash-plan-high, high (первая проба — сбой сервера, повторная проба — принять с находками); reviewer-code → cash-plan-high, high (принять с находками); reviewer-kb → cash-plan-high, high (принять с находками).
Находки: P1 нет. P2: невоспроизводимые grep-команды в доказательствах
(исправлено: пересобраны с `grep -E`); нет красного прогона на базе
(`delivery-test.log` — фактический прогон helper-теста на старом `config.ts`;
`skill-testpilot.txt` — проба скилла на 1.9.2); трассировка helper-теста
вела на target, а не на spec Г9/К3.3 — исправлено в `967f72e`; P3: дублирование
проверок флагов в delivery-тестах — убрано в `967f72e`. Доработок воркера: 1.

sync: origin настроен, push целевой ветки — после merge.

Статус: влит 17.12.
