"""Tests that need no model and no BigQuery. Run: python -m unittest discover tests"""
import sys
import unittest
from pathlib import Path
from types import SimpleNamespace as NS

sys.path.insert(0, str(Path(__file__).parent.parent))
import tools
from agent import ask
from checker import unsupported
from run_test import passed

SIZES = [tools.get_rtd_by_size("Grocery", 2025, 2026)]


def say(text):
    return NS(message=NS(content=text, tool_calls=None))


def use(name, **args):
    return NS(message=NS(content="", tool_calls=[NS(function=NS(name=name, arguments=args))]))


def script(*replies):
    left = list(replies)
    return lambda messages: left.pop(0)


GET = use("get_rtd_by_size", channel="Grocery", start_year=2025, end_year=2026)


class Checker(unittest.TestCase):
    def test_accepts_exact_and_rounded(self):
        for t in ["375 ml reached $1,499,633 in 2026.", "375 ml reached $1.50M, up 11%.", "Sales hit $1.5 million, up 11.4 percent.",
                  "1.75 L fell 5.7%, or $143K.", "Stores bought 147,924 bottles of 375 ml.", "1. 750 ml grew 16%."]:
            self.assertEqual(unsupported(t, SIZES), [], t)

    def test_ignores_years_next_to_punctuation(self):
        for t in ["From 2025 to 2026, 375 ml grew 11.4%.", "In 2026, 2025, and 2017: up 11.4%.", "Up 11.4% (2025-2026)."]:
            self.assertEqual(unsupported(t, SIZES), [], t)

    def test_rejects_made_up_numbers(self):
        for t in ["375 ml reached $1.7M.", "375 ml grew 25%.", "375 ml made $2M.", "Sales were 11,400 bottles.",
                  "It grew $11.4.", "Sales rose 1,499,633%."]:
            self.assertTrue(unsupported(t, SIZES), t)


    def test_forecast_miss_is_a_fact(self):
        forecast = [tools.get_forecast("Club", "Ready-to-drink")]
        self.assertEqual(unsupported("The model was 35.7% too high.", forecast), [])


class Loop(unittest.TestCase):
    def test_good_answer(self):
        r = ask("q", script(GET, say("375 ml grew 11.4% to $1.50M.")))
        self.assertEqual(r["status"], "verified")

    def test_fixes_bad_number(self):
        r = ask("q", script(GET, say("375 ml grew 40%."), say("375 ml grew 11.4%.")))
        self.assertEqual((r["status"], r["caught"]), ("verified", [["40%"]]))

    def test_blocks_if_never_fixed(self):
        r = ask("q", script(GET, *[say("It grew 40%.")] * 3))
        self.assertEqual(r["status"], "blocked")
        self.assertNotIn("40", r["answer"])

    def test_must_use_a_tool(self):
        r = ask("q", script(*[say("Sales went up.")] * 3))
        self.assertEqual(r["status"], "blocked")

    def test_recovers_from_bad_tool_call(self):
        r = ask("q", script(use("get_rtd_by_size", channel="Target", start_year=2025, end_year=2026), GET, say("Up 11.4%.")))
        self.assertEqual(r["status"], "verified")

    def test_refuses(self):
        r = ask("q", script(use("cannot_answer", reason="No shopper prices.")))
        self.assertEqual(r["status"], "cannot_answer")


class Scoring(unittest.TestCase):
    def test_direction_counts(self):
        q = {"type": "number", "expected": "-5.7%"}
        self.assertTrue(passed(q, {"status": "verified", "answer": "It fell 5.7%."}))
        self.assertTrue(passed(q, {"status": "verified", "answer": "It is 5.7% below 2021."}))
        self.assertTrue(passed(q, {"status": "verified", "answer": "It changed by -5.7%."}))
        self.assertFalse(passed(q, {"status": "verified", "answer": "It grew 5.7%."}))
        self.assertFalse(passed(q, {"status": "verified", "answer": "It grew 5.7% (2025-2026)."}))


if __name__ == "__main__":
    unittest.main()
