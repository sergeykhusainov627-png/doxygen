#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""forecheck.py — проверка JSON-выгрузки метаданных Fore.

Зачем: JSON приходит из двух источников — разбора `.fore` (tools/fore2json.py) и
стенда (fore/FOREDOC_EXPORT.fore, IForeRuntime.BindToAssembly). Перед сборкой
документации полезно убедиться, что структура целая, а после стендовой выгрузки —
сравнить её с разбором исходников.

    python tools/forecheck.py build/fore.json
    python tools/forecheck.py build/fore-stand.json --compare build/fore.json
    python tools/forecheck.py build/fore-stand.json --quiet     # только ошибки

Код возврата: 0 — ошибок нет, 1 — есть структурные ошибки.
Схема: tools/fore.schema.json (справочно; проверка здесь без внешних зависимостей).
"""

from __future__ import annotations

import argparse
import json
import sys

CLASS_KINDS = {"class", "interface", "enum"}
METHOD_KINDS = {"sub", "function", "constructor", "destructor"}


# --------------------------------------------------------------------------- #
# Проверка структуры
# --------------------------------------------------------------------------- #

def _req(obj: dict, key: str, types, path: str, errors: list[str]) -> None:
    if key not in obj:
        errors.append(f"{path}.{key}: отсутствует")
        return
    value = obj[key]
    if not isinstance(value, types):
        errors.append(f"{path}.{key}: ожидается {types}, получено {type(value).__name__}")
    elif isinstance(value, str) and key in ("name", "id") and not value.strip():
        errors.append(f"{path}.{key}: пустая строка")


def _opt(obj: dict, key: str, types, path: str, errors: list[str]) -> None:
    if key in obj and not isinstance(obj[key], types):
        errors.append(f"{path}.{key}: ожидается {types}, получено {type(obj[key]).__name__}")


def _check_params(method: dict, path: str, errors: list[str]) -> None:
    params = method.get("params")
    if params is None:
        return
    if not isinstance(params, list):
        errors.append(f"{path}.params: ожидается массив")
        return
    for j, p in enumerate(params):
        pp = f"{path}.params[{j}]"
        if not isinstance(p, dict):
            errors.append(f"{pp}: ожидается объект")
            continue
        _req(p, "name", str, pp, errors)
        _opt(p, "type", str, pp, errors)
        _opt(p, "default", str, pp, errors)
        _opt(p, "is_var", bool, pp, errors)


def _check_method(method: dict, path: str, errors: list[str]) -> None:
    if not isinstance(method, dict):
        errors.append(f"{path}: ожидается объект")
        return
    _req(method, "name", str, path, errors)
    _req(method, "kind", str, path, errors)
    kind = method.get("kind")
    if isinstance(kind, str) and kind not in METHOD_KINDS:
        errors.append(f"{path}.kind: неизвестный вид «{kind}»")
    _opt(method, "access", str, path, errors)
    _opt(method, "static", bool, path, errors)
    _opt(method, "result", str, path, errors)
    _opt(method, "summary", str, path, errors)
    _check_params(method, path, errors)


def _check_class(cls: dict, path: str, errors: list[str]) -> None:
    if not isinstance(cls, dict):
        errors.append(f"{path}: ожидается объект")
        return
    _req(cls, "name", str, path, errors)
    _req(cls, "kind", str, path, errors)
    kind = cls.get("kind")
    if isinstance(kind, str) and kind not in CLASS_KINDS:
        errors.append(f"{path}.kind: неизвестный вид «{kind}»")
    _opt(cls, "parent", str, path, errors)
    _opt(cls, "access", str, path, errors)
    _opt(cls, "summary", str, path, errors)
    for key in ("methods", "properties", "fields"):
        value = cls.get(key)
        if value is not None and not isinstance(value, list):
            errors.append(f"{path}.{key}: ожидается массив")
    for j, m in enumerate(cls.get("methods") or []):
        _check_method(m, f"{path}.methods[{j}]", errors)
    for j, p in enumerate(cls.get("properties") or []):
        pp = f"{path}.properties[{j}]"
        if not isinstance(p, dict):
            errors.append(f"{pp}: ожидается объект")
            continue
        _req(p, "name", str, pp, errors)
        _opt(p, "type", str, pp, errors)
    for j, f in enumerate(cls.get("fields") or []):
        fp = f"{path}.fields[{j}]"
        if not isinstance(f, dict):
            errors.append(f"{fp}: ожидается объект")
            continue
        _req(f, "name", str, fp, errors)
        _req(f, "type", str, fp, errors)


def check(data: object) -> tuple[list[str], list[str]]:
    """Возвращает (ошибки, предупреждения)."""
    errors: list[str] = []
    warns: list[str] = []
    if not isinstance(data, dict):
        return ["корень JSON: ожидается объект"], warns
    assemblies = data.get("assemblies")
    if not isinstance(assemblies, list):
        return ["assemblies: отсутствует или не массив"], warns

    ids: set[str] = set()
    for i, asm in enumerate(assemblies):
        path = f"assemblies[{i}]"
        if not isinstance(asm, dict):
            errors.append(f"{path}: ожидается объект")
            continue
        _req(asm, "id", str, path, errors)
        asm_id = asm.get("id")
        if isinstance(asm_id, str):
            if asm_id in ids:
                warns.append(f"повторяется идентификатор сборки: {asm_id}")
            ids.add(asm_id)
        _opt(asm, "title", str, path, errors)
        _opt(asm, "summary", str, path, errors)
        _opt(asm, "file", str, path, errors)

        classes = asm.get("classes")
        if classes is not None and not isinstance(classes, list):
            errors.append(f"{path}.classes: ожидается массив")
        seen_classes: set[str] = set()
        for j, cls in enumerate(classes or []):
            _check_class(cls, f"{path}.classes[{j}]", errors)
            name = cls.get("name") if isinstance(cls, dict) else None
            if isinstance(name, str):
                if name in seen_classes:
                    warns.append(f"{asm_id}: повторяется класс {name}")
                seen_classes.add(name)

        subs = asm.get("subs")
        if subs is not None and not isinstance(subs, list):
            errors.append(f"{path}.subs: ожидается массив")
        seen_subs: set[str] = set()
        for j, sub in enumerate(subs or []):
            _check_method(sub, f"{path}.subs[{j}]", errors)
            name = sub.get("name") if isinstance(sub, dict) else None
            if isinstance(name, str):
                if name in seen_subs:
                    warns.append(f"{asm_id}: повторяется процедура/функция {name}")
                seen_subs.add(name)

        for j, const in enumerate(asm.get("consts") or []):
            cp = f"{path}.consts[{j}]"
            if not isinstance(const, dict):
                errors.append(f"{cp}: ожидается объект")
                continue
            _req(const, "name", str, cp, errors)
            _opt(const, "value", str, cp, errors)

        for j, var in enumerate(asm.get("vars") or []):
            vp = f"{path}.vars[{j}]"
            if not isinstance(var, dict):
                errors.append(f"{vp}: ожидается объект")
                continue
            _req(var, "name", str, vp, errors)
            _req(var, "type", str, vp, errors)
    return errors, warns


# --------------------------------------------------------------------------- #
# Статистика и сравнение
# --------------------------------------------------------------------------- #

def stats(data: dict) -> dict:
    asms = data.get("assemblies") or []
    classes = methods = props = consts = docs = total_members = 0
    for asm in asms:
        for cls in asm.get("classes") or []:
            classes += 1
            for m in cls.get("methods") or []:
                methods += 1
                total_members += 1
                if (m.get("summary") or "").strip():
                    docs += 1
            for p in cls.get("properties") or []:
                props += 1
                total_members += 1
                if (p.get("summary") or "").strip():
                    docs += 1
        methods += len(asm.get("subs") or [])
        total_members += len(asm.get("subs") or [])
        for m in asm.get("subs") or []:
            if (m.get("summary") or "").strip():
                docs += 1
        consts += len(asm.get("consts") or [])
    return {
        "assemblies": len(asms),
        "classes": classes,
        "methods": methods,
        "properties": props,
        "consts": consts,
        "docs": docs,
        "members": total_members,
    }


def _index(data: dict) -> dict[str, set[str]]:
    """Плоский индекс имён для сравнения двух выгрузок."""
    result: dict[str, set[str]] = {"classes": set(), "methods": set()}
    for asm in data.get("assemblies") or []:
        asm_id = str(asm.get("id") or "")
        for cls in asm.get("classes") or []:
            cls_name = f"{asm_id}.{cls.get('name')}"
            result["classes"].add(cls_name)
            for m in cls.get("methods") or []:
                result["methods"].add(f"{cls_name}.{m.get('name')}")
        for m in asm.get("subs") or []:
            result["methods"].add(f"{asm_id}.{m.get('name')}")
    return result


def compare(current: dict, base: dict) -> list[str]:
    cur, old = _index(current), _index(base)
    lines: list[str] = []
    for kind in ("classes", "methods"):
        missing = sorted(old[kind] - cur[kind])
        extra = sorted(cur[kind] - old[kind])
        lines.append(f"{kind}: совпало {len(old[kind] & cur[kind])} из {len(old[kind])}")
        for name in missing[:20]:
            lines.append(f"  нет в текущей выгрузке: {name}")
        if len(missing) > 20:
            lines.append(f"  ... ещё {len(missing) - 20}")
        for name in extra[:20]:
            lines.append(f"  лишнее в текущей выгрузке: {name}")
        if len(extra) > 20:
            lines.append(f"  ... ещё {len(extra) - 20}")
    return lines


# --------------------------------------------------------------------------- #
# Точка входа
# --------------------------------------------------------------------------- #

def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="Проверить JSON-выгрузку метаданных Fore")
    ap.add_argument("json", help="файл выгрузки (build/fore.json)")
    ap.add_argument("--compare", default="", help="эталон для сравнения (например, разбор исходников)")
    ap.add_argument("--quiet", action="store_true", help="печатать только ошибки")
    args = ap.parse_args(argv)

    try:
        with open(args.json, "r", encoding="utf-8") as fh:
            data = json.load(fh)
    except OSError as exc:
        print(f"forecheck: не удалось прочитать {args.json}: {exc}", file=sys.stderr)
        return 1
    except json.JSONDecodeError as exc:
        print(f"forecheck: JSON не разбирается ({args.json}): {exc}", file=sys.stderr)
        return 1

    errors, warns = check(data)
    info = stats(data)

    if not args.quiet:
        print(
            f"forecheck: сборок {info['assemblies']}, классов {info['classes']}, "
            f"методов/функций {info['methods']}, свойств {info['properties']}, "
            f"констант {info['consts']}"
        )
        if info["members"]:
            pct = round(100 * info["docs"] / info["members"])
            print(f"  описаний у членов: {info['docs']} из {info['members']} ({pct}%)")

    for w in warns:
        print(f"  предупреждение: {w}")
    for e in errors:
        print(f"  ОШИБКА: {e}", file=sys.stderr)

    if args.compare:
        try:
            with open(args.compare, "r", encoding="utf-8") as fh:
                base = json.load(fh)
        except (OSError, json.JSONDecodeError) as exc:
            print(f"forecheck: эталон не прочитан ({args.compare}): {exc}", file=sys.stderr)
            return 1
        print(f"\nСравнение с {args.compare}:")
        for line in compare(data, base):
            print("  " + line)

    if errors:
        print(f"forecheck: структурных ошибок {len(errors)}", file=sys.stderr)
        return 1
    if not args.quiet:
        print("forecheck: структура корректна")
    return 0


if __name__ == "__main__":
    sys.exit(main())
