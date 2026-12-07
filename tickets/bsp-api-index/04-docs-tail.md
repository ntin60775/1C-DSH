# Т4 «Доки и хвосты»

Оценка: ~1–2 ч. Блокеры: Т1, Т3.

## Зачем

`docs/ops/continue.md` — источник истины старта сессии — держит открытые
обязательства re-vendor пака; `park-adaptation-report.md` описывает
вендоринг как норму; `README`, `AGENTS.md`, `contour-components` называют
зеркало соседом. После Т3 эти тексты врут и вернут пак в работу.

## Что делается

- `docs/ops/continue.md`: хвост re-vendor закрыт; записано новое
  состояние — пак выведен, факты БСП из `unica.view` через `1c-bsp-api`,
  парк без пака, слежение снято.
- `docs/ops/park-adaptation-report.md`: помечен снимком до вывода пака.
- `docs/reference/contour-components.md`, `README.md`, `AGENTS.md`: строки
  про `1c-ssl-skills`/пак `bsp` убраны или помечены архивом с тегом
  `v0.18.1` и путём `~/home/dev/personal/1c-ssl-skills`.
- Карта потерь из Т1 связана ссылкой из доков.
- Запись о снятии слежения: `unica-watch.md` и scheduled-задача без
  `ssl`/`bsp` (сделано 07.12), критерий воспроизводим.

## Демо-путь

Новая сессия в репо контура: `docs/ops/continue.md` не велит re-vendor,
`grep` по докам не находит маршрутов на пак; KB `lint --strict` чист.

## Критерии приёмки (падают на базовом коммите)

1. `grep -n "re-vendor" docs/ops/continue.md` пуст; на базе — 2 строки.
2. `grep -rn "1c-ssl-skills" README.md AGENTS.md docs/reference/contour-components.md`
   — только архивная запись с тегом; на базе — «сосед» без статуса.
3. `python3 .agents/skills/kb-search/gitmark.py lint --strict` — чисто.
4. В `docs/ops/unica-watch.md` нет строки источника, пина и чек-листа
   синка зеркала; на базе — есть.

## Границы

- Скилл — Т1; канон — Т2; парк — Т3.
- Историю закрытых юнитов и архивные снимки не переписываем.

## Блокеры

Т1, Т3.