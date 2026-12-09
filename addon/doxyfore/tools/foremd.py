#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""foremd.py — рендеринг описания модуля Fore в Markdown для Doxygen.

Библиотека без побочных эффектов: принимает словарь модуля (та же схема, что у
fore2json.py и у стендового экспортёра fore/FOREDOC_EXPORT.fore) и возвращает
готовую Markdown-страницу с анкорами `fore_*`, `cls_*`, `m_*`, `sub_*`.

Страницы собирает fore2md.py; здесь — только разметка.
"""

from __future__ import annotations

import os
import re

# --------------------------------------------------------------------------- #
# Экранирование и мелкая разметка
# --------------------------------------------------------------------------- #

def slug(text: str) -> str:
    """Приводит имя к виду, пригодному для анкора Doxygen."""
    text = (text or "").lower()
    text = re.sub(r"[^0-9a-z_]+", "_", text)
    text = re.sub(r"_+", "_", text).strip("_")
    return text or "item"


def md_text(text: str) -> str:
    """Экранирует текст так, чтобы Doxygen не принял его за команду или тег."""
    if not text:
        return ""
    text = text.replace("\\", "\\\\")
    text = text.replace("@", "\\@")
    text = text.replace("<", "\\<").replace(">", "\\>")
    return text.strip()


def cell(text: str) -> str:
    """Текст для ячейки таблицы Markdown: экранируем разделитель столбцов."""
    return md_text(text).replace("|", "\\|")


def code_span(text: str) -> str:
    """Инлайн-код; обратная кавычка внутри заменяется, чтобы не разорвать span."""
    return "`" + (text or "").replace("`", "'") + "`"


def short(text: str, limit: int = 150) -> str:
    """Первое предложение (или обрезка) — для таблиц, чтобы они не расползались."""
    if not text:
        return ""
    text = text.strip()
    m = re.match(r"^(.+?[.:;!?])\s", text + " ")
    if m and len(m.group(1)) <= limit:
        return m.group(1)
    if len(text) <= limit:
        return text
    cut = text[:limit].rsplit(" ", 1)[0].rstrip(",;:—-")
    return cut + "…"


def signature(method: dict) -> str:
    kind = {
        "sub": "Sub",
        "function": "Function",
        "constructor": "Constructor",
        "destructor": "Destructor",
    }.get(method.get("kind", "sub"), "Sub")
    params = "; ".join(
        ("Var " if p.get("is_var") else "")
        + p.get("name", "")
        + (": " + p["type"] if p.get("type") else "")
        + (" = " + p["default"] if p.get("default") else "")
        for p in method.get("params") or []
    )
    text = f"{kind} {method['name']}({params})"
    if method.get("result"):
        text += f": {method['result']}"
    return text


def anchor(prefix: str, *parts: str) -> str:
    return prefix + "_" + "_".join(slug(p) for p in parts)


def unique_anchors(methods: list[dict], prefix: str, *scope: str) -> list[str]:
    """Анкоры для списка методов; перегрузки получают суффикс _2, _3, …."""
    seen: dict[str, int] = {}
    result = []
    for method in methods:
        name = method["name"]
        seen[name] = seen.get(name, 0) + 1
        suffix = "" if seen[name] == 1 else f"_{seen[name]}"
        result.append(anchor(prefix, *scope, name + suffix))
    return result


def params_table(params: list[dict]) -> list[str]:
    if not params:
        return []
    lines = ["", "| Параметр | Тип | Примечание |", "|----------|-----|------------|"]
    for p in params:
        name = ("**Var** " if p.get("is_var") else "") + code_span(p["name"])
        note = f"по умолчанию {code_span(p['default'])}" if p.get("default") else ""
        lines.append(f"| {name} | {cell(p['type']) or '—'} | {note} |")
    return lines


# --------------------------------------------------------------------------- #
# Блоки описания
# --------------------------------------------------------------------------- #

def method_block(method: dict, anc: str) -> list[str]:
    """Подробное описание одного метода."""
    out: list[str] = [f"#### {md_text(method['name'])} {{#{anc}}}", ""]
    flags = []
    if method.get("kind") == "constructor":
        flags.append("конструктор")
    if method.get("kind") == "destructor":
        flags.append("деструктор")
    if method.get("static"):
        flags.append("static")
    if method.get("access"):
        flags.append(method["access"])
    head = code_span(signature(method))
    if flags:
        head += " — " + ", ".join(flags)
    out += [head, ""]
    if method.get("summary"):
        out += [md_text(method["summary"]), ""]
    out += params_table(method.get("params") or [])
    if method.get("result"):
        out += ["", f"**Возвращает:** {code_span(method['result'])}"]
    out.append("")
    return out


def class_block(cls: dict, mod: str) -> list[str]:
    anc = anchor("cls", mod, cls["name"])
    out: list[str] = [f"### {md_text(cls['name'])} {{#{anc}}}", ""]
    if cls.get("summary"):
        out += [md_text(cls["summary"]), ""]

    meta = []
    if cls.get("parent") and cls["parent"].lower() not in ("object", ""):
        meta.append(f"**Родитель:** {code_span(cls['parent'])}")
    if cls.get("access"):
        meta.append(f"**Доступ:** {cls['access']}")
    if meta:
        out += [" · ".join(meta), ""]

    fields = cls.get("fields") or []
    if fields:
        out += ["#### Поля", "", "| Поле | Тип | Описание |", "|------|-----|----------|"]
        for f in fields:
            name = code_span(f["name"]) + (" (static)" if f.get("static") else "")
            out.append(
                f"| {name} | {cell(f.get('type')) or '—'} | {cell(short(f.get('summary'))) or '—'} |"
            )
        out.append("")

    props = cls.get("properties") or []
    if props:
        out += ["#### Свойства", "", "| Свойство | Тип | Описание |", "|----------|-----|----------|"]
        for p in props:
            out.append(
                f"| {code_span(p['name'])} | {cell(p.get('type')) or '—'} | "
                f"{cell(short(p.get('summary'))) or '—'} |"
            )
        out.append("")

    methods = cls.get("methods") or []
    if methods:
        anchors = unique_anchors(methods, "m", mod, cls["name"])
        out += ["#### Методы", "", "| Метод | Сигнатура | Описание |", "|-------|-----------|----------|"]
        for method, anc in zip(methods, anchors):
            out.append(
                f"| [{md_text(method['name'])}](#{anc}) | {cell(signature(method))} | "
                f"{cell(short(method.get('summary'))) or '—'} |"
            )
        out.append("")
        for method, anc in zip(methods, anchors):
            out += method_block(method, anc)
    return out


# --------------------------------------------------------------------------- #
# Страницы
# --------------------------------------------------------------------------- #

def render_module(module: dict) -> str:
    """Markdown-страница одного модуля Fore."""
    mod = slug(module.get("id") or module.get("title") or "module")
    file_name = os.path.basename(module.get("file", ""))
    out: list[str] = [f"# {md_text(module.get('title') or module.get('id'))} {{#fore_{mod}}}", ""]
    if module.get("summary"):
        out += [md_text(module["summary"]), ""]
    out += [f"**Модуль:** {code_span(module.get('id', ''))} · **Файл:** {code_span(file_name)}", ""]

    classes = module.get("classes") or []
    subs = module.get("subs") or []
    consts = module.get("consts") or []

    counts = []
    if classes:
        counts.append(f"классов — {len(classes)}")
    if subs:
        counts.append(f"процедур/функций — {len(subs)}")
    if consts:
        counts.append(f"констант — {len(consts)}")
    if counts:
        out += ["*" + ", ".join(counts) + "*", ""]

    if classes:
        out += ["## Классы", "", "| Класс | Родитель | Методов | Описание |",
                "|-------|----------|---------|----------|"]
        for cls in classes:
            link = f"[{md_text(cls['name'])}](#{anchor('cls', mod, cls['name'])})"
            parent = cls.get("parent") or "Object"
            out.append(
                f"| {link} | {cell(parent)} | {len(cls.get('methods') or [])} | "
                f"{cell(short(cls.get('summary'))) or '—'} |"
            )
        out.append("")
        for cls in classes:
            out += class_block(cls, mod)

    if subs:
        anchors = unique_anchors(subs, "sub", mod)
        out += ["## Процедуры и функции", "", "| Имя | Сигнатура | Описание |",
                "|-----|-----------|----------|"]
        for method, anc in zip(subs, anchors):
            out.append(
                f"| [{md_text(method['name'])}](#{anc}) | {cell(signature(method))} | "
                f"{cell(short(method.get('summary'))) or '—'} |"
            )
        out.append("")
        for method, anc in zip(subs, anchors):
            out += [f"### {md_text(method['name'])} {{#{anc}}}", "", code_span(signature(method)), ""]
            if method.get("summary"):
                out += [md_text(method["summary"]), ""]
            out += params_table(method.get("params") or [])
            if method.get("result"):
                out += ["", f"**Возвращает:** {code_span(method['result'])}"]
            out.append("")

    if consts:
        out += ["## Константы", "", "| Имя | Значение | Описание |", "|-----|----------|----------|"]
        for c in consts:
            out.append(
                f"| {code_span(c['name'])} | {cell(c.get('value'))} | "
                f"{cell(short(c.get('summary'))) or '—'} |"
            )
        out.append("")

    return "\n".join(out).rstrip() + "\n"


def render_mainpage(assemblies: list[dict], title: str = "") -> str:
    """Титульная страница: сводка по модулям со ссылками на их страницы."""
    title = title or "Документация API Fore"
    modules = len(assemblies)
    classes = sum(len(a.get("classes") or []) for a in assemblies)
    subs = sum(len(a.get("subs") or []) for a in assemblies)

    out = [f"# {md_text(title)} {{#mainpage}}", ""]
    out += [
        f"Сгенерировано из исходников Fore: **модулей** — {modules}, "
        f"**классов** — {classes}, **процедур и функций** — {subs}.",
        "",
        "Каждый модуль Fore — отдельная страница: классы с полями и методами, "
        "глобальные процедуры/функции с параметрами, константы. "
        "Комментарии к объявлениям перенесены из исходников.",
        "",
        "## Модули",
        "",
        "| Модуль | Классов | Процедур/функций | Описание |",
        "|--------|---------|------------------|----------|",
    ]
    for a in sorted(assemblies, key=lambda x: (x.get("title") or x.get("id") or "").lower()):
        mod = slug(a.get("id") or a.get("title") or "module")
        name = a.get("title") or a.get("id")
        out.append(
            f"| [{md_text(name)}](@ref fore_{mod}) | {len(a.get('classes') or [])} | "
            f"{len(a.get('subs') or [])} | {cell(short(a.get('summary'), 120)) or '—'} |"
        )
    out.append("")
    return "\n".join(out)
