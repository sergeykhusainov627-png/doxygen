#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""fore2md.py — преобразование выгрузки метаданных Fore в Markdown для Doxygen.

Вход — JSON той же схемы, что отдают:
  * tools/fore2json.py            (разбор исходников .fore, работает без стенда);
  * fore/FOREDOC_EXPORT.fore      (стендовый экспорт через IForeRuntime.BindToAssembly).

Выход — каталог с Markdown-страницами: по странице на модуль + mainpage.md.
Doxygen разбирает Markdown штатно, поэтому для получения HTML нужен только Doxyfile.

    python tools/fore2md.py --json build/fore.json --out docs/generated
    doxygen Doxyfile
"""

from __future__ import annotations

import argparse
import json
import os
import sys

from foremd import render_mainpage, render_module, slug


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="Преобразовать JSON метаданных Fore в Markdown для Doxygen")
    ap.add_argument("--json", required=True, help="файл метаданных (build/fore.json)")
    ap.add_argument("--out", required=True, help="каталог для .md (docs/generated)")
    ap.add_argument("--title", default="", help="заголовок mainpage (перекрывает title из JSON)")
    args = ap.parse_args(argv)

    with open(args.json, "r", encoding="utf-8") as fh:
        data = json.load(fh)
    assemblies = data.get("assemblies") or []

    os.makedirs(args.out, exist_ok=True)

    # чистим только то, что генерировали сами (по префиксу страниц Fore)
    for name in os.listdir(args.out):
        if name.endswith(".md"):
            os.remove(os.path.join(args.out, name))

    used: dict[str, int] = {}
    written = 0
    for module in assemblies:
        base = slug(module.get("id") or module.get("title") or "module")
        used[base] = used.get(base, 0) + 1
        name = base if used[base] == 1 else f"{base}_{used[base]}"
        with open(os.path.join(args.out, name + ".md"), "w", encoding="utf-8", newline="\n") as fh:
            fh.write(render_module(module))
        written += 1

    title = args.title or data.get("title") or ""
    with open(os.path.join(args.out, "mainpage.md"), "w", encoding="utf-8", newline="\n") as fh:
        fh.write(render_mainpage(assemblies, title))

    print(f"fore2md: страниц {written} + mainpage -> {args.out}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
