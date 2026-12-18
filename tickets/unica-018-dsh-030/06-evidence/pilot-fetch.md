# T6 — живой протокол на пилоте `erp-demo` (К6.3)

Дата: 2026-12-18. Хост DSH: `1240267`, запущен 13:09:20; на диске лежал
`lib/`, собранный из T6 (`src/unica-daemon.ts`, HEAD `f6ba775`), — до
мержа T6 в main. Стенд `1c-db` и testpilot-клиент не поднимались; ручного
перезапуска демона Unica не было.

## Процессы и локаль после обычного рестарта хоста

- Старый демон без локали (pid `1131711`) исчез; контур поднял новый
  демон `1240477` (ppid — хост `1240267`, старт 13:09:28):
  `unica --daemon --state-root /home/prog7/.dsh/unica/provider-state
  --core-identity d1494f9e… --idle-grace-ms 900000`, в
  `/proc/1240477/environ` — `LANG=ru_RU.UTF-8`.
- MCP-процесс Unica `1240288` (ppid — хост): в его окружении `LANG`,
  `LC_*`, `LANGUAGE` отсутствуют; есть `UNICA_RUNTIME_MANIFEST`,
  `UNICA_PROVIDER_STATE_DIR` и остальные `UNICA_*`. Именно это окружение
  наследует MCP без вмешательства контура.
- Хост `1240267`: в окружении `LANG=ru_RU.UTF-8`, `LANGUAGE=`.
- Демон Unica один (`unica --daemon` — одна строка).

## Вызовы через MCP `unica` из сессии `erp-demo`

1. `unica.run {op:"fetch", args:{}, dryRun:false}` — task
   `1a890947-3639-4f60-9871-1560499da5a4`: `ok:true`,
   `snapshotId:0f59a0ba3f51422484d10bced770040f`, snapshot
   `.build/unica/fetch/0f59a0ba3f51422484d10bced770040f`, `sourceSet:main`,
   `sourceFingerprint:sha256:cd4111a4…`, generation
   `294d04421ebbc84a92d9f2a4eb40a2bc00000000`, `changed` — создан снимок.
2. `unica.run {op:"fetch.accept", args:{snapshotId:0f59a0ba3f51422484d10bced770040f}, dryRun:true}`
   — task `d1945066-016e-47e9-9b30-5b93dfd57075`: `ok:true`, `ready:true`,
   `accepted:false` (сухой прогон, снимок не принят).
3. `unica.run {op:"fetch.drop", args:{snapshotId:0f59a0ba3f51422484d10bced770040f}, dryRun:false}`
   — task `99bdd20f-86da-40d7-bc33-5b0b94dc53b5`: `ok:true`, `removed:true`.

После drop каталог `.build/unica/fetch` удалён (оставшийся пустой
`.fetch-cleanup` убран `rmdir`). `git -C erp-demo status --porcelain=v1` —
`?? .agents/upgrade/lock`; `git diff --stat` пуст, `git diff --quiet` —
exit 0.

## База для сравнения

До T6 тот же штатный запуск (MCP-процесс Unica без `LANG`, демон без
локали) давал `unica.run fetch` → `provider_unavailable`:
`Authentication in the infobase is required to perform the operation /
Password <redacted>; stderr: Invalid seek` (task
`ff04ed0b-c13a-473a-9a19-e9bdf29a8b30`; T4,
`tickets/unica-018-dsh-030/04-evidence/unica-smoke.md`). Ручной перезапуск
демона с `LANG=ru_RU.UTF-8` восстанавливал `fetch` (там же).

Т6 закрывает дефект штатно: после рестарта хоста контур сам держит демон
Unica с UTF-8 локалью, MCP-процесс остаётся без локали, `fetch` проходит
без ручных действий.
