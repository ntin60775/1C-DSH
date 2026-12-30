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

Решением оператора скилл УТР полностью вынесен из OntoShip в отдельный
репозиторий `/home/prog7/home/dev/personal/simplified-technical-russian`
(проекция GitHub `ntin60775/simplified-technical-russian`). На машине
скилл подключает глобальная ссылка
`~/.agents/skills/simplified-technical-russian`, а словарь терминов —
`~/.agents/glossary.json`.

OntoShip версии `v7.2.0` больше не содержит бандл `simplified-technical-russian`
и не управляет его установкой. Установщик, движок обновлений и тесты
вендор-копии удалены из OntoShip. Проектная копия
`.agents/skills/simplified-technical-russian` удалена из 1C-DSH. Старые
копии из остальных проектов и worktree перенесены в архив
`~/.dsh/state/ontoship/legacy-archive/utr-external-repo-20261230/`.

Сторож `tests/test_process_skills.py` проверяет двенадцать процессных
скиллов (добавлен `orchestrator`) и отсутствие проектной копии УТР.
Линтер по `.agents/skills` теперь чист без исключений. Вендор-файл скилла
не менялся: ключ `version` остаётся в источнике, DSH его игнорирует.
