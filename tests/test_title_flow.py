"""Offline gate/revision/delivery tests using the real orchestration and mocked I/O."""
import json
import socket
import unittest
from contextlib import ExitStack
from types import SimpleNamespace
from unittest.mock import patch

from tests.test_title_rule import package
from vtm_autopilot import __main__ as cli, delivery, editor_gate, parser


def response(data):
    return SimpleNamespace(
        stop_reason="end_turn", content=[{"type": "text", "text": json.dumps(data)}]
    )


APPROVED = {"verdict": "APPROVED", "hinweise": []}


class TitleFlowTests(unittest.TestCase):
    def setUp(self):
        stack = ExitStack()
        self.addCleanup(stack.close)
        for method in ("connect", "connect_ex"):
            stack.enter_context(patch.object(socket.socket, method, side_effect=AssertionError("network forbidden")))
        self.mock = {}
        for path, value in {
            "ghost.get_recent_posts": [],
            "backlog.load": [],
            "generator.load_system_prompt": "system",
            "generator.build_user_prompt": "user",
            "generator.generate": response(package()),
            "generator.revise": response(package()),
            "editor_gate.review": APPROVED,
            "delivery.prepare": None,
            "delivery.resume": 0,
        }.items():
            self.mock[path] = stack.enter_context(patch("vtm_autopilot." + path, return_value=value))

    def test_bad_title_corrected_once_then_semantic_gate_and_delivery(self):
        bad = package()
        bad["title"] = "Warum KI hilft"
        self.mock["generator.generate"].return_value = response(bad)
        self.assertEqual(cli.generate_run(journal={}), 0)
        self.mock["generator.revise"].assert_called_once()
        self.assertIn("TITEL", self.mock["generator.revise"].call_args.args[2][0])
        self.mock["editor_gate.review"].assert_called_once()
        self.mock["delivery.prepare"].assert_called_once()
        self.assertEqual(self.mock["delivery.prepare"].call_args.args[1]["title"], package()["title"])
        self.mock["delivery.resume"].assert_called_once()

    def test_failed_title_revision_blocks_all_delivery_even_if_editor_would_approve(self):
        bad = package()
        bad["title"] = "Kann KI den Schadenprozess verbessern?"
        self.mock["generator.generate"].return_value = response(bad)
        self.mock["generator.revise"].return_value = response(bad)
        with self.assertRaises(editor_gate.GateError):
            cli.generate_run(journal={})
        self.mock["generator.revise"].assert_called_once()
        self.mock["editor_gate.review"].assert_not_called()
        self.mock["delivery.prepare"].assert_not_called()
        self.mock["delivery.resume"].assert_not_called()

    def test_candidate_not_just_article_checked(self):
        bad = package()
        bad["verworfene_kandidaten"][0]["thema"] = "Ob KI Daten bereinigt"
        self.mock["generator.generate"].return_value = response(bad)
        self.mock["generator.revise"].return_value = response(bad)
        with self.assertRaises(editor_gate.GateError):
            cli.generate_run(journal={})
        self.assertIn("THEMENVORSCHLÄGE", self.mock["generator.revise"].call_args.args[2][0])
        self.mock["delivery.prepare"].assert_not_called()

    def test_semantic_candidate_rejection_also_uses_single_revision(self):
        bad = package()
        bad["verworfene_kandidaten"][0]["thema"] = "Digitalisierung bei Versicherern"
        self.mock["generator.generate"].return_value = response(bad)
        self.mock["editor_gate.review"].side_effect = [
            {"verdict": "REJECTED", "hinweise": ["THEMENVORSCHLAG 1: keine konkrete Aussage"]},
            APPROVED,
        ]
        self.assertEqual(cli.generate_run(journal={}), 0)
        first, second = self.mock["editor_gate.review"].call_args_list
        self.assertEqual(first.args[3][0]["thema"], "Digitalisierung bei Versicherern")
        self.assertEqual(second.args[3], package()["verworfene_kandidaten"])
        self.mock["generator.revise"].assert_called_once()
        self.mock["delivery.prepare"].assert_called_once()

    def test_revision_introducing_question_is_blocked(self):
        bad = package()
        bad["title"] = "Was KI verändert"
        self.mock["generator.revise"].return_value = response(bad)
        self.mock["editor_gate.review"].return_value = {"verdict": "REJECTED", "hinweise": ["Zu kurz"]}
        with self.assertRaises(editor_gate.GateError):
            cli.generate_run(journal={})
        self.mock["editor_gate.review"].assert_called_once()
        self.mock["delivery.prepare"].assert_not_called()


class GateAndDeliveryTests(unittest.TestCase):
    def test_candidate_titles_reach_real_gate_prompt(self):
        data = package()
        prompt = editor_gate.build_gate_input(data["title"], data["excerpt"], data["html"],
                                             data["verworfene_kandidaten"])
        self.assertIn(json.dumps(["APIs senken den Erfassungsaufwand"], ensure_ascii=False), prompt)
        self.assertIn("THEMENVORSCHLÄGE", prompt)

    def test_uncreated_checkpoint_invalid_title_blocks_assets_and_ghost(self):
        bad = package()
        bad["title"] = "Ist KI bereit?"
        with patch("vtm_autopilot.assets.validate") as assets, patch("vtm_autopilot.ghost.create_draft") as ghost:
            with self.assertRaises(parser.TitleRuleError):
                delivery.resume({"pending": {"package": bad, "draft": None, "draft_started": False}})
            assets.assert_not_called()
            ghost.assert_not_called()

    def test_bad_candidate_cannot_be_checkpointed(self):
        data = package()
        data["verworfene_kandidaten"][0]["thema"] = "Welche API passt"
        with patch("vtm_autopilot.state.save") as save:
            with self.assertRaises(parser.TitleRuleError):
                delivery.prepare({}, data, APPROVED, False)
            save.assert_not_called()


if __name__ == "__main__":
    unittest.main()
