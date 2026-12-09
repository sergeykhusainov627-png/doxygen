#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""doxyfore.py — входной фильтр Doxygen для модулей Fore (.fore -> Markdown).

Doxygen не знает язык Fore, но умеет пропускать входные файлы через фильтр и
разбирать результат как Markdown. Этот скрипт печатает в stdout Markdown-страницу
модуля: классы, поля, методы, свойства, процедуры/функции, константы, комментарии.

Подключение (Doxyfile):

    FILE_PATTERNS     = *.fore
    EXTENSION_MAPPING = fore=md
    FILTER_PATTERNS   = *.fore="python tools/doxyfore.py"

Проверка вручную:

    python tools/doxyfore.py path/to/Module.fore > Module.md
"""

from __future__ import annotations

import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from fore2json import parse_module   # noqa: E402
from foremd import render_module     # noqa: E402


def main(argv: list[str]) -> int:
    if len(argv) != 2:
        sys.stderr.write("usage: doxyfore.py <file.fore>\n")
        return 2
    # Doxygen читает вывод фильтра как UTF-8 независимо от кодовой страницы консоли.
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", newline="\n")
    sys.stdout.write(render_module(parse_module(argv[1])))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
