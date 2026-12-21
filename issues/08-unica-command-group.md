# Unica command.set не задаёт Group: команды раздела получают неверную группу

- Статус: open
- Метки: bug
- Источник: сессия
- Проекция: https://github.com/IngvarConsulting/unica/issues/3763

## Что не так

`command.add` для команд обработки создал их с
`<Group>FormNavigationPanelGoTo</Group>`. Для команд подсистемы/раздела нужна
`NavigationPanelOrdinary`; у `command.set` поля `Group` нет, поменять группу
средствами Unica нельзя. Раздел «Интеграция с сайтом (РХ)» в командном
интерфейсе не появлялся (testpilot показывал 14 разделов без него), пока
XML обработки не поправили файлом на `NavigationPanelOrdinary` (разовый
обход, 18.12.2026; 5 команд).

## Что сделать

1. Добавить `Group` в контракт `command.set` (и/или параметр `command.add`) с
   допустимыми значениями платформенного перечисления групп команд.
2. Для команд, добавляемых в подсистему, выбирать корректную группу по
   умолчанию, а не `FormNavigationPanelGoTo`.
3. Регрессия: команда обработки в расширении + подсистема, после `apply`
   раздел виден в командном интерфейсе (testpilot), группа —
   `NavigationPanelOrdinary`.

## Дополнение по сессии 02 site-integration (21.12.2026)

Unica 0.18.0, тикет 02: новая команда `ЖурналОбмена` в новой обработке получила
`<Group>FormNavigationPanelGoTo</Group>`. `command.set` поля `Group` не имеет,
`props.set` к `Command` не применяется. Разовый обход — `NavigationPanelOrdinary`
в XML обработки; после записи команда подсистемы видна, права и команда проверены
тестом 02.

## Сделано (контурная часть)

- Ограничение и рецепт разового обхода — `skills/1c-contour/SKILL.md`,
  раздел «Ограничения поверхности Unica»; якорный тест
  `tests/test_unica_surface_limits.py`. Сам фикс — у поставщика Unica,
  ишью `IngvarConsulting/unica#3763` открыто.
