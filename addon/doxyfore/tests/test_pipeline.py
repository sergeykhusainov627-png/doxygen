#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Автотесты разбора .fore, рендеринга Markdown и выгрузки «со стенда».

Запуск:  python -m unittest discover -s tests -v
"""

from __future__ import annotations

import json
import os
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "tools"))

import fore2json  # noqa: E402
import forecheck  # noqa: E402
import foremd     # noqa: E402

SAMPLE = os.path.join(HERE, "sample.fore")
STAND_JSON = os.path.join(HERE, "stand-export.sample.json")


class ForeParseTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.mod = fore2json.parse_module(SAMPLE)

    def test_module_header(self) -> None:
        self.assertEqual(self.mod["id"], "SAMPLE_LIB")
        self.assertEqual(self.mod["title"], "sample")
        self.assertTrue(self.mod["summary"].startswith("Библиотека примеров"))

    def test_const(self) -> None:
        self.assertEqual(len(self.mod["consts"]), 1)
        const = self.mod["consts"][0]
        self.assertEqual(const["name"], "SAMPLE_MAX")
        self.assertEqual(const["value"], "10")
        self.assertIn("Предел", const["summary"])

    def test_class(self) -> None:
        self.assertEqual(len(self.mod["classes"]), 1)
        cls = self.mod["classes"][0]
        self.assertEqual(cls["name"], "TPoint")
        self.assertEqual(cls["parent"], "Object")
        self.assertIn("Точка на плоскости", cls["summary"])
        self.assertEqual([f["name"] for f in cls["fields"]], ["X", "Y"])
        self.assertEqual(cls["fields"][0]["summary"], "координата X")
        self.assertEqual([m["name"] for m in cls["methods"]], ["Create", "Length"])

    def test_constructor_and_function(self) -> None:
        cls = self.mod["classes"][0]
        create, length = cls["methods"]
        self.assertEqual(create["kind"], "constructor")
        self.assertEqual([p["name"] for p in create["params"]], ["AX", "AY"])
        self.assertEqual(create["params"][0]["type"], "Double")
        self.assertEqual(length["kind"], "function")
        self.assertEqual(length["result"], "Double")
        self.assertEqual(length["summary"], "длина радиус-вектора")

    def test_global_subs(self) -> None:
        names = [s["name"] for s in self.mod["subs"]]
        self.assertEqual(names, ["Add", "Reset"])
        add, reset = self.mod["subs"]
        self.assertEqual(add["kind"], "function")
        self.assertEqual(add["params"][0]["type"], "Integer")
        self.assertEqual(reset["kind"], "sub")
        self.assertEqual(reset["params"][0]["default"], "0")


class ForeMarkdownTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.md = foremd.render_module(fore2json.parse_module(SAMPLE))

    def test_anchors(self) -> None:
        self.assertIn("{#fore_sample_lib}", self.md)
        self.assertIn("{#cls_sample_lib_tpoint}", self.md)
        self.assertIn("m_sample_lib_tpoint_length", self.md)
        self.assertIn("sub_sample_lib_add", self.md)

    def test_tables_and_signatures(self) -> None:
        self.assertIn("| Поле | Тип | Описание |", self.md)
        self.assertIn("`Function Length(): Double`", self.md)
        self.assertIn("`Constructor Create(AX: Double; AY: Double)`", self.md)

    def test_escaping(self) -> None:
        self.assertEqual(foremd.md_text(r"a\b@c<d>"), r"a\\b\@c\<d\>")
        self.assertEqual(foremd.slug("MOD_PHD_X"), "mod_phd_x")

    def test_unique_anchors(self) -> None:
        methods = [{"name": "Do"}, {"name": "Do"}, {"name": "Other"}]
        anchors = foremd.unique_anchors(methods, "m", "mod", "cls")
        self.assertEqual(
            anchors, ["m_mod_cls_do", "m_mod_cls_do_2", "m_mod_cls_other"]
        )


class StandExportTest(unittest.TestCase):
    """Выгрузка со стенда: без полей/констант, с XML-описаниями."""

    @classmethod
    def setUpClass(cls) -> None:
        with open(STAND_JSON, "r", encoding="utf-8") as fh:
            cls.data = json.load(fh)
        cls.mod = cls.data["assemblies"][0]
        cls.md = foremd.render_module(cls.mod)

    def test_schema_ok(self) -> None:
        errors, warns = forecheck.check(self.data)
        self.assertEqual(errors, [])
        self.assertEqual(warns, [])

    def test_stats(self) -> None:
        info = forecheck.stats(self.data)
        self.assertEqual(info["assemblies"], 1)
        self.assertEqual(info["classes"], 1)
        self.assertEqual(info["methods"], 4)

    def test_render_without_fields(self) -> None:
        self.assertNotIn("| Поле | Тип | Описание |", self.md)
        self.assertIn("#### Свойства", self.md)
        self.assertIn("#### Методы", self.md)
        self.assertIn("Создать точку", self.md)
        self.assertIn("`Function Length(): Double`", self.md)

    def test_compare_with_itself(self) -> None:
        lines = forecheck.compare(self.data, self.data)
        self.assertTrue(any("совпало" in line for line in lines))


if __name__ == "__main__":
    unittest.main()
