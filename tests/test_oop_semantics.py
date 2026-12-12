"""Regression for the Python 3.15 classes and interactive OOP explanations."""

from dataclasses import FrozenInstanceError, dataclass
from pathlib import Path
import typing
import unittest


ROOT = Path(__file__).resolve().parents[1]


class OOPSemanticsTests(unittest.TestCase):
    def test_frozen_fields_are_not_recursively_frozen(self):
        @dataclass(frozen=True, slots=True)
        class Payload:
            values: list[int]

        item = Payload([])
        with self.assertRaises(FrozenInstanceError):
            item.values = [1]
        item.values.append(3)
        self.assertEqual(item.values, [3])
        with self.assertRaises(TypeError):
            hash(item)

    def test_slots_do_not_remove_an_inherited_dict_or_identity_hash(self):
        class Plain:
            pass

        class Slotted(Plain):
            __slots__ = ("point",)

        item = Slotted()
        item.extra = 1
        self.assertEqual(item.__dict__, {"extra": 1})
        self.assertEqual(hash(item), object.__hash__(item))

    @unittest.skipUnless(hasattr(typing, "disjoint_base"), "requires Python 3.15")
    def test_disjoint_marker_does_not_block_runtime_inheritance(self):
        @typing.disjoint_base
        class A:
            pass

        @typing.disjoint_base
        class B:
            pass

        class C(A, B):
            pass

        self.assertTrue(A.__disjoint_base__)
        self.assertIsInstance(C(), B)
        with self.assertRaises(TypeError):
            type("InvalidLayout", (int, str), {})

    def test_both_pages_keep_the_same_safety_boundaries(self):
        for page in ("python_3_15_oop_classes.html", "python_3_15_oop_interactive_lab.html"):
            with self.subTest(page=page):
                html = (ROOT / page).read_text(encoding="utf-8")
                self.assertIn("參與雜湊的欄位皆可雜湊時", html)
                self.assertIn("共享的可變值與複合操作仍須同步", html)
                self.assertIn("裝飾器本身不做執行期限制", html)
                self.assertNotIn("達成 Free-Threading 安全", html)


if __name__ == "__main__":
    unittest.main()
