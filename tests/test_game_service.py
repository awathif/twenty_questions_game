import unittest
from types import SimpleNamespace
from unittest.mock import patch

from game_service import apply_turn, answer_question, GameBackendUnavailable, GameMoveError, make_hint


class GameServiceTests(unittest.TestCase):
    def make_state(self, used=0, hinted=False):
        return {"id": "game-1", "secret_id": "moon", "category": "place",
                "history": [], "used": used, "hinted": hinted, "status": "playing"}

    def test_question_uses_existing_langgraph_answer_node(self):
        node_update = {"history": [{"who": "you", "text": "Is it in space?"}, {"who": "host", "text": "yes"}], "used": 1}
        with patch("twenty.graph.answer_question", return_value=node_update) as graph_node, \
             patch("twenty.llm.ask_json") as model_call:
            answer = answer_question("moon", "Is it in space?")
        self.assertEqual(answer, "yes")
        graph_node.assert_called_once()
        model_call.assert_not_called()

    def test_correct_guess_wins_and_records_state(self):
        result = apply_turn(self.make_state(), "guess", "The Moon")
        self.assertEqual(result["status"], "won")
        self.assertEqual(result["used"], 1)
        self.assertEqual(result["history"][-1]["who"], "host")

    def test_hint_uses_existing_langgraph_hint_node(self):
        update = {"history": [{"who": "host", "text": "Hint: It has craters."}], "used": 1, "hinted": True}
        with patch("twenty.graph.give_hint", return_value=update) as graph_node, \
             patch("twenty.llm.ask_json", return_value=SimpleNamespace(hint="It has craters.")):
            result = make_hint("moon")
        self.assertEqual(result, "It has craters.")
        graph_node.assert_called_once()

    def test_guess_uses_existing_langgraph_guess_node(self):
        update = {"history": [{"who": "you", "text": "Is it The Moon?"}, {"who": "host", "text": "Congratulations! You have got it right!"}], "used": 1, "status": "won"}
        with patch("twenty.graph.check_guess", return_value=update) as graph_node:
            result = apply_turn(self.make_state(), "guess", "The Moon")
        self.assertEqual(result["status"], "won")
        graph_node.assert_called_once()

    def test_hint_is_not_available_before_ten_questions(self):
        with self.assertRaises(GameMoveError):
            apply_turn(self.make_state(used=9), "hint", "")

    def test_game_state_reaches_lost_after_twentieth_question(self):
        state = self.make_state(used=19)
        with patch("game_service.answer_question", return_value="yes"):
            result = apply_turn(state, "ask", "Does it orbit Earth?")
        self.assertEqual(result["status"], "lost")
        self.assertEqual(result["used"], 20)
        self.assertIn("moon", result["history"][-1]["text"].lower())

    def test_missing_ai_key_returns_actionable_backend_error(self):
        with patch("twenty.graph.ask_json", side_effect=RuntimeError("OPENAI_API_KEY is not set.")):
            with self.assertRaisesRegex(GameBackendUnavailable, "OPENAI_API_KEY"):
                apply_turn(self.make_state(), "ask", "Is it alive?")

    def test_provider_rejection_returns_settings_guidance(self):
        with patch("twenty.graph.ask_json", side_effect=ValueError("unauthorized")):
            with self.assertRaisesRegex(GameBackendUnavailable, "Settings"):
                apply_turn(self.make_state(), "ask", "Is it alive?")

    def test_invalid_action_is_rejected(self):
        with self.assertRaises(GameMoveError):
            apply_turn(self.make_state(), "cheat", "")


if __name__ == "__main__":
    unittest.main()
