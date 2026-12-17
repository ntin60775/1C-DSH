# T1 — Контур на DSH 0.3.0-rc.2

Срез: Г2 спеки «Обновление контура 1C-DSH до DSH 0.3.0-rc.2» — контур
собирается и проверяется на DSH `0.3.0-rc.2`; профиль и хост в этом
тикете не трогаются.

Блокеры: нет.

## Демо-путь

`pnpm install && pnpm typecheck && pnpm test && pnpm build` на дереве
тикета; в `package.json` видны `@deepseek-ai/cordis 4.2.0`,
`@deepseek-ai/dsh-agent|dsh-session|dsh-tools|dsh-working-directory`
`0.3.0-rc.2` и `engines.dsh: ^0.3.0-rc.2`; `README.md` и
`docs/dsh-install.md` требуют DSH `0.3.0-rc.2+`.

## Критерии приёмки

| ID | проверяет | артефакт | проверка | ожидание |
|---|---|---|---|---|
| К1.1 | Г2 | tickets/unica-018-dsh-030/01-evidence/package-diff.txt | probe tickets/unica-018-dsh-030/01-evidence/package-diff.txt | В `package.json` devDeps `@deepseek-ai/cordis 4.2.0` и пакеты `dsh-agent`, `dsh-session`, `dsh-tools`, `dsh-working-directory` версии `0.3.0-rc.2`, `engines.dsh: ^0.3.0-rc.2`, `pnpm-lock.yaml` обновлён; на базе `0.2.2-rc.1`/cordis `4.1.0` без `engines.dsh` — критерий красный; `pnpm install`, `pnpm typecheck`, `pnpm test` exit 0 |
| К1.2 | Г2 | tickets/unica-018-dsh-030/01-evidence/build.log | probe tickets/unica-018-dsh-030/01-evidence/build.log | Охранник (источник: `README.md`, `docs/dsh-install.md` требуют сборку перед поставкой): `pnpm build` exit 0, собранный `lib/` соответствует изменённому `src/` |
| К1.3 | Г2 | tickets/unica-018-dsh-030/01-evidence/dsh-requirement.txt | probe tickets/unica-018-dsh-030/01-evidence/dsh-requirement.txt | `README.md` и `docs/dsh-install.md` требуют DSH `0.3.0-rc.2+`; старый минимум `0.2.2-rc.2+` не встречается; на базе критерий красный |

## Носители

`package.json`, `pnpm-lock.yaml`, `README.md`, `docs/dsh-install.md`.

## Не входит

Правка `docs/UNICA.md` о минимуме DSH и каталоге Unica (T2), установка
testpilot и скилл (T3), доставка helper (T3), живой смоук (T4).
