# Doxygen + Fore (`addon/doxyfore`)

Дополнение к Doxygen для языка **Fore** (платформа «Форсайт»): Doxygen не знает этот
язык, поэтому `.fore` либо игнорируется, либо разбирается как текст. Набор добавляет
Fore в конвейер Doxygen двумя способами:

* **основной (рекомендуется)** — `.fore` разбирается в метаданные (JSON), затем
  преобразуется в **Markdown**, который Doxygen понимает штатно;
* **прямой** — Doxygen сам вызывает фильтр `doxyfore.py` для каждого `.fore`
  (`INPUT_FILTER` + `EXTENSION_MAPPING = fore=md`).

Оба способа дают одинаковый результат: HTML-документацию с классами, полями,
методами, глобальными процедурами/функциями, константами и комментариями из кода.

## Схема

```
 .fore  ──fore2json.py──▶  fore.json  ──fore2md.py──▶  docs/generated/*.md  ──doxygen──▶  build/docs/html
   ▲                          ▲
   │                          └── FOREDOC_EXPORT.fore (стенд, IForeRuntime.BindToAssembly)
   └── исходники из репозитория Форсайт
```

Схема JSON у обоих источников (разбор исходников и выгрузка со стенда) одна и та же,
поэтому источник можно менять, не трогая генератор Markdown.

## Быстрый старт

```powershell
# 1) разобрать .fore, собрать Markdown и HTML
powershell -File build-docs.ps1 -Source "F:\Scheduler Tasks\Fore" -Title "Планировщик задач"
# (PowerShell 7: pwsh -File build-docs.ps1 ...)

# 2) открыть результат
start build\docs\html\index.html
```

Отдельные шаги:

```powershell
python tools\fore2json.py --src "F:\Scheduler Tasks\Fore" --out build\fore.json
python tools\fore2md.py   --json build\fore.json --out docs\generated
tools\doxygen\doxygen.exe Doxyfile
```

Портативный Doxygen 1.13.2 лежит в `tools/doxygen/` (распакован из
`doxygen-1.13.2.windows.x64.bin.zip`); системный Doxygen тоже подойдёт.

## Прямой режим: Doxygen сам читает .fore

Вместо генерации `.md` можно отдать Doxygen исходники как есть:

```ini
INPUT             = "F:/Scheduler Tasks/Fore"
FILE_PATTERNS     = *.fore
EXTENSION_MAPPING = fore=md
FILTER_PATTERNS   = *.fore="C:\doxygen-fore\doxyfore.cmd"
OUTPUT_DIRECTORY  = build/docs-filter
```

`doxyfore.py` печатает Markdown-страницу модуля в stdout, Doxygen разбирает её как
Markdown. Проверено: страницы `fore_<модуль>.html`, анкоры классов/методов, таблицы,
перекрёстные ссылки.

**Важно (Windows):** путь к фильтру не должен содержать пробелов — Doxygen не
экранирует аргумент командной строки. Если репозиторий лежит в каталоге с пробелами,
используйте junction без пробелов:

```powershell
New-Item -ItemType Junction -Path C:\doxygen-fore -Target "E:\workspaces deepseek\Doxygen"
```

## Режим стенда: метаданные из ФАП

Если нужны данные, которых нет в тексте модуля (реально скомпилированные типы,
наследование, XML-комментарии `/// <summary>`), выгрузите метаданные со стенда
модулем `fore/FOREDOC_EXPORT.fore`:

```fore
// в любом модуле/форме на стенде (REFS: Fore;Metabase;Io)
ForeDocExport("SCHEDULER;TASKCONTAINERLIB;UIFACTORY", "F:\temp\fore.json");
```

Используется штатный API:

| Что | Чем |
|-----|-----|
| сборка Fore | `IForeServices.GetRuntime` → `IForeRuntime.BindToAssembly(Id)` |
| классы | `IForeAssembly.ClassItem` → `IForeClass` (`Name`, `ClassType`, `ParentName`, `ClassAccessSpecificatorKind`, `XMLDocumentation`) |
| методы | `IForeClass.SubItem` → `IForeSub` (`Name`, `IsResult`, `ResultName`, `IsStatic`, `IsConstructor`, `SubAccessSpecificatorKind`, `Params`, `XMLDocumentation`) |
| свойства | `IForeClass.PropertyItem` → `IForeProperty` |
| параметры | `IForeSubParams` → `IForeSubParam` (`Name`, `TypeName`, `IsVar`) |

Затем:

```powershell
powershell -File build-docs.ps1 -Json build\fore-stand.json -SkipScan
```

Ограничения стендового API: поля класса (`IForeClass` их не отдаёт), константы и
глобальные `Var` доступны только разбором исходников — поэтому разумно
комбинировать: структура и XML-комментарии со стенда, поля/константы из `.fore`.

## Что извлекается

| Сущность Fore | В документации |
|---|---|
| Модуль (файл `.fore`) | страница модуля `fore_<id>` |
| `Class X: Parent` | раздел класса: родитель, доступ, поля, свойства, методы |
| `Public Key: Integer` | поле с типом и хвостовым комментарием |
| `Sub`/`Function`/`Constructor` | сигнатура, параметры (имя, тип, `Var`, значение по умолчанию), результат, описание |
| `Property` | свойство (имя, тип, описание) |
| `Const` / глобальные `Var` | таблицы констант и переменных модуля |
| `// …`, `/// <summary>` | описание соответствующего объявления |

Комментарии-разделители `// --- Текст ---` используются как краткое описание
следующего объявления; хвостовые комментарии (`Public Key: Integer; // UNAVAIL_ID`)
становятся описанием поля.

## Ограничения

* Это **экстрактор объявлений**, а не компилятор: тела методов не разбираются,
  вложенные в методы типы не поддерживаются.
* Разбор исходников опирается на стиль проекта (объявления с `;`, `End Sub`/`End
  Function`); нестандартное форматирование может потребовать правки регулярных
  выражений в `tools/fore2json.py`.
* `AUTOLINK_SUPPORT` выключен: имена типов Fore (`IScheduledTask`) не должны
  превращаться в ссылки на несуществующие сущности.
* Прямой режим (фильтр) на Windows требует пути к скрипту без пробелов.

## Состав

Все пути — относительно этого каталога (в Doxygen он лежит как `addon/doxyfore/`):

```
Doxyfile                    конфигурация Doxygen (Markdown-маршрут)
build-docs.ps1              весь конвейер одной командой
docs/STAND-TEST.md          план тестирования на стенде
tools/fore2json.py          разбор .fore → JSON
tools/fore2md.py            JSON → docs/generated/*.md (+ mainpage)
tools/foremd.py             рендеринг Markdown-страниц (используется fore2md и doxyfore)
tools/doxyfore.py           входной фильтр Doxygen (.fore → Markdown в stdout)
tools/doxyfore.cmd          обёртка фильтра для Windows
tools/forecheck.py          проверка JSON и сравнение источников
tools/fore.schema.json      JSON-схема выгрузки (справочно)
fore/FOREDOC_EXPORT.fore    выгрузка метаданных со стенда (Fore, API Форсайт)
fore/FOREDOCEXPORT.fore     форма для тестирования на стенде (кнопки + лог)
fore/FOREDOC_SAMPLE.fore    сборка-образец с XML-комментариями для проверки шага 4
tests/                      юнит-тесты и образцы выгрузки
docs/generated/             сгенерированные страницы (артефакт)
build/                      fore.json и HTML (артефакт)
```

## Тесты

```powershell
# юнит-тесты разбора и рендеринга (эталонный tests/sample.fore)
python -m unittest discover -s tests -v

# проверка структуры выгрузки и сравнение двух источников
python tools/forecheck.py build/fore.json
python tools/forecheck.py tests/stand-export.sample.json --compare build/fore.json
```

`tests/stand-export.sample.json` — выгрузка «в форме стенда» (без полей и констант,
с XML-комментариями): на ней проверяется, что маршрут стенда даёт те же страницы.

## Тестирование на стенде

Модуль `fore/FOREDOC_EXPORT.fore` (версия 1.0) и форма `fore/FOREDOCEXPORT.fore`
готовы к проверке на стенде:

* `ForeDocSelfTest` — 9 проверок экранирования JSON/XML-комментариев без обращения
  к репозиторию, возвращает текстовый отчёт;
* `ForeDocExportDemo` — пишет `C:\temp\foredoc\fore.json` и возвращает путь;
* `ForeDocExport(Ids, OutPath)` — выгрузка набора сборок; ошибка одной сборки не
  срывает остальные;
* запись файла — UTF-8 (`File.OpenTextWriter` + `CodePage.UTF8`), каталог создаётся;
* форма `FOREDOCEXPORT` — поля Id/пути, кнопки «Самопроверка», «Демо-выгрузка»,
  «Выгрузить сборки» и лог в Memo: тестировать можно без правки кода.

Полный пошаговый план, ожидаемые результаты, чек-лист и таблица типовых проблем —
в [docs/STAND-TEST.md](docs/STAND-TEST.md). Готовый архив для передачи на стенд:
`dist/foredoc-stand-1.0.zip`.

## Проверено

* Doxygen 1.13.2, Python 3.14, Windows.
* 17 модулей `F:\Scheduler Tasks\Fore`: 28 классов, 331 глобальная процедура/функция,
  ещё ~200 методов внутри классов; `forecheck` — структура корректна.
* Оба маршрута: HTML-страницы, анкоры, таблицы, перекрёстные ссылки, кириллица.
* Стендовый JSON (симуляция `tests/stand-export.sample.json`) собирается в HTML
  без полей и констант — страницы, классы, методы и описания на месте.
* `FOREDOC_EXPORT.fore` — линтер проекта: 0 предупреждений (компиляция и запуск —
  на стенде, см. docs/STAND-TEST.md).

## Ссылки

* Форк Doxygen с этим набором:
  <https://github.com/sergeykhusainov627-png/doxygen/tree/fore-support/addon/doxyfore>
* Исходный Doxygen: <https://github.com/doxygen/doxygen>
* Документация Doxygen по фильтрам: `INPUT_FILTER`, `FILTER_PATTERNS`,
  `EXTENSION_MAPPING`.
