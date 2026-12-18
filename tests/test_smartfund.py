"""Offline regression tests using a disposable database and the saved model outputs."""

import json
import sqlite3
from contextlib import closing
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import patch

import analyse_funds as analysis
import build_database as db
import evaluate_prompts
from smartfund import assistant, comparison, reports

EVIDENCE = Path(__file__).resolve().parents[1] / "docs" / "evidence"


def saved_cases(name):
    return json.loads((EVIDENCE / name).read_text(encoding="utf-8"))["cases"]


class SmartFundTests(TestCase):
    @classmethod
    def setUpClass(cls):
        folder = TemporaryDirectory()
        cls.addClassCleanup(folder.cleanup)
        cls.path = Path(folder.name) / "test.db"
        cls.data = db.validated_data()
        cls.names = dict(zip(cls.data.fund_id, cls.data.fund_name))
        with closing(sqlite3.connect(cls.path)) as con, con:
            db.save_data(con, cls.data)
        for module in (assistant, comparison, evaluate_prompts):
            override = patch.object(module, "DATABASE", cls.path)
            override.start()
            cls.addClassCleanup(override.stop)

    def question(self, text, previous=None):
        with patch.object(assistant, "ask_model", side_effect=OSError("Offline test")):
            return assistant.plan_question(text, "2025-12", [], self.names, previous)

    def test_return_and_growth_are_distinct(self):
        self.assertEqual(len(self.data), 240)
        first = self.data.iloc[0]
        self.assertEqual((first.fund_id, first.month), ("F01", "2024-01"))
        self.assertEqual(first.net_flow, -10_000_000)
        self.assertEqual(first.return_pct, 5)
        self.assertEqual(first.aum_growth_pct, 3)

    def test_bad_close_breaks_two_checks(self):
        raw = analysis.load_funds(analysis.SOURCE)
        raw.loc[0, "reported_closing_aum_chf"] += 1_000_000
        result = analysis.analyse(raw)
        self.assertEqual(result.at[0, "gap"], 1_000_000)
        self.assertEqual(result.at[1, "continuity_gap"], -1_000_000)

    def test_portfolio_closing_aum(self):
        plan = self.question("What was total AUM in December 2025?")
        result, sql, params = assistant.query_plan(plan)
        self.assertEqual(result.iloc[0].closing, 3_175_023_355)
        self.assertNotIn("2025-12", sql)
        self.assertIn("2025-12", params)

    def test_outflows_and_month_follow_up(self):
        plan = self.question(assistant.ASK_EXAMPLES[0])
        december = assistant.query_plan(plan)[0]
        self.assertEqual(december.fund.tolist(), ["Jura Multi-Asset"])
        self.assertEqual(december.flow.tolist(), [-4_634_085])
        follow = self.question("What about November 2025?", plan)
        november = assistant.query_plan(follow)[0]
        self.assertEqual(
            november.fund.tolist(), ["Lake Bonds", "Jura Multi-Asset", "Meadow Balanced"]
        )
        self.assertEqual(november.flow.tolist(), [-8_613_005, -5_504_188, -2_959_976])

    def test_highest_return(self):
        result = assistant.query_plan(self.question(assistant.ASK_EXAMPLES[2]))[0]
        self.assertEqual(result.iloc[0].fund, "Orchard Growth")
        self.assertAlmostEqual(result.iloc[0]["return"], 5.5, places=5)

    def test_unsupported_questions(self):
        for text in (
            "Which fund should I buy?",
            "What was AUM in March 2026?",
            "What was the return for F99?",
        ):
            with self.subTest(question=text), self.assertRaises(ValueError):
                self.question(text)

    def test_reversed_explanation_needs_review(self):
        row = evaluate_prompts.select_cases()[2]
        self.assertEqual((row.fund_id, row.month), ("F01", "2024-05"))
        text = saved_cases("basic_guided.json")[2]["Guided"]["draft"]
        self.assertFalse(reports.screen_draft(text, row))
        self.assertTrue(reports.report_flags(text, row))

    def test_saved_experiments(self):
        first, second = evaluate_prompts.select_cases(), comparison.fresh_sample()
        self.assertEqual(len({(r.fund_id, r.month) for r in first + second}), 24)
        for sample, filename, scores in (
            (first, "basic_guided.json", {"Basic": 0, "Guided": 7}),
            (second, "guided_constrained.json", {"Guided": 6, "Constrained": 12}),
        ):
            saved = saved_cases(filename)
            self.assertEqual(len(sample), 12)
            self.assertEqual(len(saved), 12)
            for row, record in zip(sample, saved):
                self.assertEqual((row.fund_name, row.month), (record["fund"], record["month"]))
                self.assertEqual(row.flows, record["net_flows_chf"])
                self.assertEqual(row.pnl, record["market_pnl_chf"])
                self.assertEqual(row.closing - row.opening, record["aum_change_chf"])
            for mode, expected in scores.items():
                passed = sum(
                    not reports.screen_draft(c[mode]["draft"], r) for r, c in zip(sample, saved)
                )
                self.assertEqual(passed, expected)
                if sample is second:
                    matches = sum(
                        reports.matches_pattern(c[mode]["draft"], r) for r, c in zip(sample, saved)
                    )
                    self.assertEqual(matches, 12 if mode == "Constrained" else 1)
