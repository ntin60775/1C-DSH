# Ревью-панель T4 — `agent-display-sandbox`

16.12, протокол `b55bf22` (8 пустых файловых баз), кода не менялось.

| Роль | Маршрут | Уровень | Вердикт |
|---|---|---|---|
| t4-spec | deepseek-account/deepseek-flash | high | принять с находками |
| t4-tests | deepseek-account/deepseek-flash | high | принять с находками |
| t4-code | deepseek-account/deepseek-flash | high | принять с находками |
| t4-kb | deepseek-account/deepseek-flash | high | принять с находками |

P1 find: first protocol lacked post-stop artifacts; проба повторена 16.12,
добавлены `pgrep-before.txt`, `isolation-after-stop1.txt`,
`cleanup-after-stopall.txt`, скрин `restart-p1.png`.

## Закрыто

- чистка после всех 8: `pgrep` 0/0/0, 8 статусов свободны, порты
  down, `.owner` 0, `.lock` пустые;
- изоляция p1: 7/7/7, p2–p8 каналы 0,08–1,0, 6111 down;
- `wmctrl` на `:0` не работает (нет EWMH) — честно, вместо него
  `xwininfo` 0 строк; `xdotool` 0;
- дата 16.12, дословные команды, пустая база и два диалога безопасности
  описаны; `.lock` без `.owner` — не аренда.

## Пробелы

- P3: нет снимка статусов p2–p8 между повторным стартом p1 и общим
  стопом; остальные семь проверены в `isolation-after-stop1.txt`.
- `1Cv8.1CL` в базах остаётся платформенным локом без процессов (снимает
  следующий старт стартера); это не аренда.
