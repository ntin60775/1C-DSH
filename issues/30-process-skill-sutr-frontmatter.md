# Процессный скилл УТР из поставки OntoShip не проходит линтер слотов DSH

- Статус: closed
- Метки: bug, upstream
- Источник: прогон `tests/test_*.py` при ship ишью 02 (коммит `7f88b9c`)
- Проекция: —

## Что не так

`tests/test_process_skills.py` (приходит из поставки OntoShip, коммит
`cd0cac0`) падает на проверке линта слотов DSH для всех процессных скиллов:

```
FAIL simplified-technical-russian: ключ 'version' не распознаётся DSH
FAIL simplified-technical-russian: нет whenToUse (DSH не увидит триггер)
```

В `.agents/skills/simplified-technical-russian/SKILL.md` стоит ключ
`version: 1.1.0` и нет `whenToUse`. Тот же файл в мастер-репозитории
`ntin60775/ontoship-ntin` (`skills/simplified-technical-russian/SKILL.md`,
строка 11) тоже содержит `version` и не содержит `whenToUse`. Значит линтер
`lint_skill_frontmatter.py` и фронтматтер скилла в самой поставке OntoShip
противоречат друг другу. В `main` 1C-DSH дефект уже был до ишью 02
(пришёл коммитами `dfe7323` и `cd0cac0`).

## Что сделать

1. Не править `.agents/skills/simplified-technical-russian/SKILL.md` руками
   в 1C-DSH: папка перезаписывается следующим апгрейдом ядра OntoShip.
2. Передать дефект поставщику OntoShip (ишью или PR в
   `ntin60775/ontoship-ntin`): в скилле заменить `version: 1.1.0` на
   допустимое поле (`metadata` или убрать) и добавить `whenToUse` по
   правилам `lint_skill_frontmatter.py`; добавить в проверку поставщика
   прогон линтера по `skills/simplified-technical-russian` в исходниках,
   а не только по установленным `.agents/skills`.
3. После выхода релиза OntoShip обновить ядро в 1C-DSH и проверить, что
   `python3 tests/test_process_skills.py` зелёный. Затем закрыть это ишью.

## Закрытие

Решением оператора скилл УТР выведен из проектной поставки и стал
глобальным на машину: одна копия живёт в репозитории OntoShip
`skills/simplified-technical-russian`, на машине её подключает ссылка
`~/.agents/skills/simplified-technical-russian`, а `install.sh` больше не
копирует скилл в проекты и убирает старую проектную копию.

Проектная копия `.agents/skills/simplified-technical-russian` удалена из
1C-DSH. Сторож `tests/test_process_skills.py` проверяет двенадцать
процессных скиллов (добавлен `orchestrator`) и отсутствие проектной копии
УТР; линтер по `.agents/skills` теперь чист без исключений. В OntoShip
добавлены `GLOBAL_SKILLS`, очистка старых копий и запись версии v7.1.0.

Вендор-файл скилла не менялся: ключ `version` остаётся в источнике, DSH
его игнорирует, а глобальный скилл не проверяется линтером 1C-DSH.
