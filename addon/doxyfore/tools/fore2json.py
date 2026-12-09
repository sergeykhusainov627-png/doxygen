#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""fore2json.py — извлечение структуры модулей Fore из исходников .fore.

Зачем: Doxygen не знает язык Fore, но отлично работает с Markdown. Этот скрипт
делает первый шаг конвейера: читает .fore и собирает метаданные (модуль, классы,
поля, методы, свойства, глобальные процедуры/функции, константы, комментарии)
в JSON. Второй шаг — fore2md.py — превращает JSON в Markdown для Doxygen.

Схема JSON совпадает с той, что отдаёт стендовый экспортёр
fore/FOREDOC_EXPORT.fore (IForeRuntime.BindToAssembly), поэтому источник данных
можно менять, не трогая генератор Markdown:

    python tools/fore2json.py --src "F:/Scheduler Tasks/Fore" --out build/fore.json
    python tools/fore2md.py   --json build/fore.json --out docs/generated

Ограничения разбора (сознательные — это не компилятор, а экстрактор):
  * разбираются объявления и комментарии; тела методов пропускаются;
  * многострочные заголовки методов склеиваются до закрывающей «;»;
  * строковые литералы учитываются при поиске «//», чтобы не резать код внутри строк.
"""

from __future__ import annotations

import argparse
import json
import os
import re
import sys
from datetime import datetime, timezone

# --------------------------------------------------------------------------- #
# Регулярные выражения объявлений Fore
# --------------------------------------------------------------------------- #

ACCESS = r"(?:Public|Private|Protected|Published)"
MODIFIERS = r"(?:(?:Shared|Final|Override|Virtual|Abstract|Class)\s+)*"

RE_ID = re.compile(r"^\s*//\s*ID:\s*([^\s/]+)", re.I)
RE_REFS = re.compile(r"^\s*//\s*REFS:\s*(.+?)\s*$", re.I)

RE_CLASS_START = re.compile(
    rf"^(?:(?P<access>{ACCESS})\s+)?Class\s+(?P<name>[A-Za-z_]\w*)"
    r"\s*(?::\s*(?P<parent>[A-Za-z_][\w\.]*))?\s*;?\s*$",
    re.I,
)
RE_CLASS_END = re.compile(r"^End\s+Class(?:\s+[A-Za-z_]\w*)?\s*;?\s*$", re.I)

RE_METHOD_START = re.compile(
    rf"^(?:(?P<access>{ACCESS})\s+)?{MODIFIERS}"
    r"(?P<kind>Sub|Function|Constructor|Destructor)\s+"
    r"(?P<name>[A-Za-z_]\w*)\s*"
    r"(?:\((?P<params>.*?)\))?\s*"
    r"(?::\s*(?P<result>[A-Za-z_][\w\.]*))?\s*;?\s*$",
    re.I | re.S,
)
RE_METHOD_HEAD = re.compile(
    rf"^(?:(?:{ACCESS})\s+)?{MODIFIERS}(?:Sub|Function|Constructor|Destructor)\s+[A-Za-z_]\w*",
    re.I,
)
RE_METHOD_END = re.compile(
    r"^End\s+(?:Sub|Function|Constructor|Destructor)(?:\s+[A-Za-z_]\w*)?\s*;?\s*$", re.I
)

RE_PROPERTY_START = re.compile(
    rf"^(?:(?P<access>{ACCESS})\s+)?{MODIFIERS}Property\s+"
    r"(?P<name>[A-Za-z_]\w*)\s*(?::\s*(?P<type>[A-Za-z_][\w\.]*))?",
    re.I,
)
RE_PROPERTY_END = re.compile(r"^End\s+Property(?:\s+[A-Za-z_]\w*)?\s*;?\s*$", re.I)

RE_CONST_SECTION = re.compile(r"^Const\s*;?\s*$", re.I)
RE_VAR_SECTION = re.compile(r"^Var\s*;?\s*$", re.I)

RE_FIELD = re.compile(
    r"^(?P<names>[A-Za-z_]\w*(?:\s*,\s*[A-Za-z_]\w*)*)\s*:\s*"
    r"(?P<type>[A-Za-z_][\w\.]*)\s*(?:=\s*(?P<default>.+?))?\s*;?\s*$"
)
RE_CONST_ITEM = re.compile(r"^(?P<name>[A-Za-z_]\w*)\s*=\s*(?P<value>.+?)\s*;?\s*$")


# --------------------------------------------------------------------------- #
# Вспомогательные функции
# --------------------------------------------------------------------------- #

def split_line_comment(line: str) -> tuple[str, str]:
    """Делит строку на код и хвостовой комментарий «//», не задевая строковые литералы.

    В Fore строки — в двойных кавычках, удвоенная кавычка внутри строки — экранирование.
    """
    in_str = False
    i = 0
    n = len(line)
    while i < n:
        ch = line[i]
        if ch == '"':
            if in_str and i + 1 < n and line[i + 1] == '"':
                i += 2
                continue
            in_str = not in_str
            i += 1
            continue
        if not in_str and ch == "/" and i + 1 < n and line[i + 1] == "/":
            return line[:i], line[i + 2:]
        i += 1
    return line, ""


def clean_comment(text: str) -> str:
    """Убирает декоративные рамки вида «--- Текст ---» и ведущие маркеры списка."""
    text = text.strip()
    text = re.sub(r"^[-—=*~#\s]+", "", text)
    text = re.sub(r"[-—=*~#\s]+$", "", text)
    return text.strip()


def parse_params(raw: str) -> list[dict]:
    """Разбирает список параметров «a, b: Integer; c: Double = 3.14».

    Возвращает [{'name','type','default','is_var'}]; имя у параметра может быть пустым.
    """
    if not raw or not raw.strip():
        return []
    groups: list[str] = []
    depth = 0
    current: list[str] = []
    for ch in raw:
        if ch in "([{":
            depth += 1
        elif ch in ")]}":
            depth -= 1
        if ch == ";" and depth == 0:
            groups.append("".join(current))
            current = []
        else:
            current.append(ch)
    groups.append("".join(current))

    result: list[dict] = []
    for group in groups:
        group = group.strip()
        if not group:
            continue
        is_var = False
        m = re.match(r"^(Var|Const|Out|In)\s+(.*)$", group, re.I | re.S)
        if m:
            is_var = m.group(1).lower() == "var"
            group = m.group(2).strip()
        if ":" not in group:
            result.append({"name": group, "type": "", "default": "", "is_var": is_var})
            continue
        names_part, type_part = group.split(":", 1)
        default = ""
        if "=" in type_part:
            type_part, default = type_part.split("=", 1)
            default = default.strip()
        type_part = type_part.strip()
        for name in names_part.split(","):
            name = name.strip()
            if name:
                result.append(
                    {"name": name, "type": type_part, "default": default, "is_var": is_var}
                )
    return result


def join_signature(lines: list[str], start: int) -> tuple[str, int]:
    """Склеивает многострочное объявление до «;» с учётом вложенности скобок.

    Хвостовые комментарии при склейке отбрасываются, иначе строка с «// …» после
    «;» выглядит как незавершённое объявление и захватывает следующий код.
    """
    buf = split_line_comment(lines[start])[0].strip()
    depth = buf.count("(") - buf.count(")")
    i = start
    while (depth > 0 or not buf.rstrip().endswith(";")) and i + 1 < len(lines):
        i += 1
        nxt = split_line_comment(lines[i])[0].strip()
        buf += " " + nxt
        depth += nxt.count("(") - nxt.count(")")
    return buf, i


def doc_text(pending: list[str], inline: str) -> str:
    """Собирает описание из блока комментариев и/или хвостового комментария."""
    parts = [p for p in pending if p]
    if inline:
        parts.append(clean_comment(inline))
    return re.sub(r"\s+", " ", " ".join(parts)).strip()


# --------------------------------------------------------------------------- #
# Разбор одного модуля
# --------------------------------------------------------------------------- #

def parse_module(path: str) -> dict:
    with open(path, "r", encoding="utf-8-sig", newline=None) as fh:
        text = fh.read()
    lines = text.replace("\r\n", "\n").replace("\r", "\n").split("\n")

    title = os.path.splitext(os.path.basename(path))[0]
    module = {
        "id": title.upper(),
        "title": title,
        "file": path.replace("\\", "/"),
        "summary": "",
        "meta": {},
        "classes": [],
        "subs": [],
        "consts": [],
        "vars": [],
    }

    # --- шапка файла: // ID:, // REFS:, первые строки описания ---
    header_summary: list[str] = []
    for raw in lines:
        stripped = raw.strip()
        if not stripped:
            if header_summary:
                break
            continue
        if not stripped.startswith("//"):
            break
        code, comment = split_line_comment(stripped)
        body = comment.strip()
        if "//" in body:                      # «// ID: X // пояснение»
            body_main, body_tail = body.split("//", 1)
            if RE_ID.match(stripped) or RE_REFS.match(stripped):
                body = body_main.strip()
            else:
                body = body_main.strip()
        m = RE_ID.match(stripped)
        if m:
            module["id"] = m.group(1)
            continue
        m = RE_REFS.match(stripped)
        if m:
            module["meta"]["refs"] = m.group(1)
            continue
        text_line = clean_comment(body)
        if re.match(r"^(Проверка|Проверено|Стенд)\b", text_line, re.I):
            continue
        if text_line:
            header_summary.append(text_line)

    module["summary"] = " ".join(header_summary[:4]).strip()

    # --- конечный автомат по объявлениям ---
    scope = "module"                              # module | class | method | property
    class_item: dict | None = None
    pending_doc: list[str] = []
    pending_access = ""
    section: str | None = None                    # 'const' | 'var' — секция модуля
    i = 0
    total = len(lines)

    while i < total:
        raw = lines[i]
        code, inline = split_line_comment(raw)
        stripped = code.strip()
        inline = inline.strip()

        # --- пустая строка / комментарий-only строка ---
        if not stripped:
            if inline and scope in ("module", "class"):
                pending_doc.append(clean_comment(inline))
            i += 1
            continue

        # --- блочный комментарий { ... } ---
        if stripped.startswith("{"):
            rest = stripped[1:]
            while "}" not in rest and i + 1 < total:
                i += 1
                rest = lines[i]
            i += 1
            continue

        # --- XML-документация «/// <summary>…</summary>» ---
        if stripped.startswith("///"):
            body = re.sub(r"</?summary\s*>", "", stripped[3:].strip(), flags=re.I)
            if body:
                pending_doc.append(clean_comment(body))
            i += 1
            continue

        # --- модификатор доступа отдельной строкой ---
        if re.match(rf"^{ACCESS}\s*$", stripped, re.I) and scope in ("class", "module"):
            pending_access = stripped.lower()
            i += 1
            continue

        # --- объявление без тела (интерфейсы, прототипы): выходим из «метода»,
        #     если встретили конструкцию уровня класса ---
        if scope == "method" and (
            RE_CLASS_END.match(stripped)
            or RE_METHOD_HEAD.match(stripped)
            or RE_PROPERTY_START.match(stripped)
            or (class_item is not None and RE_FIELD.match(stripped))
        ):
            scope = "class" if class_item is not None else "module"

        # --- конец метода ---
        if RE_METHOD_END.match(stripped):
            if scope == "method":
                scope = "module"
            pending_doc = []
            i += 1
            continue

        # --- конец свойства (class_item остаётся текущим классом) ---
        if RE_PROPERTY_END.match(stripped):
            if scope == "property":
                scope = "class"
            pending_doc = []
            i += 1
            continue

        # --- конец класса ---
        if RE_CLASS_END.match(stripped):
            if scope == "class":
                scope = "module"
                class_item = None
            pending_doc = []
            i += 1
            continue

        # --- заголовок класса ---
        m = RE_CLASS_START.match(stripped)
        if m and scope == "module":
            class_item = {
                "name": m.group("name"),
                "kind": "class",
                "parent": m.group("parent") or "Object",
                "access": (m.group("access") or pending_access or "private").lower(),
                "summary": doc_text(pending_doc, inline),
                "line": i + 1,
                "fields": [],
                "methods": [],
                "properties": [],
            }
            module["classes"].append(class_item)
            scope = "class"
            pending_doc, pending_access, section = [], "", None
            i += 1
            continue

        # --- свойство ---
        m = RE_PROPERTY_START.match(stripped)
        if m and scope == "class" and class_item is not None:
            class_item["properties"].append(
                {
                    "name": m.group("name"),
                    "type": m.group("type") or "",
                    "access": (m.group("access") or pending_access or "public").lower(),
                    "summary": doc_text(pending_doc, inline),
                    "line": i + 1,
                }
            )
            scope = "property"
            pending_doc, pending_access = [], ""
            i += 1
            continue

        # --- метод/конструктор ---
        if RE_METHOD_HEAD.match(stripped) and scope in ("class", "module"):
            sig, last = join_signature(lines, i)
            sig_code, sig_inline = split_line_comment(sig)
            m = RE_METHOD_START.match(sig_code.strip())
            if not m:
                # сигнатура не разобралась — пропускаем объявление целиком
                i = last + 1
                continue
            method = {
                "name": m.group("name"),
                "kind": m.group("kind").lower(),
                "access": (
                    m.group("access")
                    or pending_access
                    or ("private" if scope == "class" else "public")
                ).lower(),
                "static": bool(re.search(r"\bShared\b", sig_code, re.I)),
                "result": m.group("result") or "",
                "params": parse_params(m.group("params") or ""),
                "summary": doc_text(pending_doc, sig_inline or inline),
                "line": i + 1,
            }
            if scope == "class" and class_item is not None:
                class_item["methods"].append(method)
            else:
                module["subs"].append(method)
            scope = "method"
            pending_doc, pending_access = [], ""
            i = last + 1
            continue

        # --- секции Const / Var на уровне модуля ---
        if RE_CONST_SECTION.match(stripped):
            section = "const"
            i += 1
            continue
        if RE_VAR_SECTION.match(stripped):
            if scope in ("method", "property"):
                i += 1
                continue
            section = "var"
            i += 1
            continue

        # --- элемент Const ---
        if section == "const" and scope == "module":
            m = RE_CONST_ITEM.match(stripped)
            if m:
                module["consts"].append(
                    {
                        "name": m.group("name"),
                        "value": m.group("value").strip(),
                        "summary": doc_text(pending_doc, inline),
                        "line": i + 1,
                    }
                )
                pending_doc = []
                i += 1
                continue

        # --- элемент Var (глобальные переменные модуля) ---
        if section == "var" and scope == "module":
            m = RE_FIELD.match(stripped)
            if m and "(" not in stripped:
                for name in [x.strip() for x in m.group("names").split(",")]:
                    module["vars"].append(
                        {
                            "name": name,
                            "type": m.group("type"),
                            "summary": doc_text(pending_doc, inline),
                            "line": i + 1,
                        }
                    )
                pending_doc = []
                i += 1
                continue

        # --- поля класса ---
        if scope == "class" and class_item is not None:
            rest = stripped
            prefix_access = ""
            m = re.match(rf"^(?P<access>{ACCESS})\s+(?P<rest>.+)$", rest, re.I)
            if m:
                prefix_access = m.group("access").lower()
                rest = m.group("rest").strip()
            is_static = False
            sm = re.match(rf"^{MODIFIERS}(?P<rest>.+)$", rest, re.I)
            if sm:
                is_static = bool(re.search(r"\bShared\b", rest, re.I))
                rest = sm.group("rest").strip()
            fm = RE_FIELD.match(rest)
            if fm and "(" not in rest:
                for name in [x.strip() for x in fm.group("names").split(",")]:
                    class_item["fields"].append(
                        {
                            "name": name,
                            "type": fm.group("type"),
                            "access": (prefix_access or pending_access or "public").lower(),
                            "static": is_static,
                            "summary": doc_text(pending_doc, inline),
                            "line": i + 1,
                        }
                    )
                pending_doc, pending_access = [], ""
                i += 1
                continue

        # --- всё остальное: тело метода/свойства, «Begin», «End If» и т.п. ---
        if scope in ("method", "property"):
            pending_doc = []
        i += 1

    return module


# --------------------------------------------------------------------------- #
# Точка входа
# --------------------------------------------------------------------------- #

def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="Извлечь структуру модулей Fore в JSON")
    ap.add_argument("--src", required=True, help="каталог с .fore (обход рекурсивный)")
    ap.add_argument("--out", required=True, help="файл результата, например build/fore.json")
    ap.add_argument("--title", default="", help="заголовок проекта для mainpage")
    args = ap.parse_args(argv)

    files: list[str] = []
    for root, _dirs, names in os.walk(args.src):
        for name in names:
            if name.lower().endswith(".fore"):
                files.append(os.path.join(root, name))
    files.sort()

    assemblies = [parse_module(path) for path in files]

    data = {
        "generated": datetime.now(timezone.utc).astimezone().isoformat(timespec="seconds"),
        "source": "fore2json.py",
        "root": os.path.abspath(args.src).replace("\\", "/"),
        "title": args.title,
        "assemblies": assemblies,
    }

    out_dir = os.path.dirname(os.path.abspath(args.out))
    os.makedirs(out_dir, exist_ok=True)
    with open(args.out, "w", encoding="utf-8", newline="\n") as fh:
        json.dump(data, fh, ensure_ascii=False, indent=2)

    classes = sum(len(a["classes"]) for a in assemblies)
    subs = sum(len(a["subs"]) for a in assemblies)
    print(
        f"fore2json: модулей {len(assemblies)}, классов {classes}, "
        f"процедур/функций {subs} -> {args.out}"
    )
    return 0


if __name__ == "__main__":
    sys.exit(main())
