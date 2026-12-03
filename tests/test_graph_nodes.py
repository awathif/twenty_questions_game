import unittest
from types import SimpleNamespace
from unittest.mock import patch

from twenty.graph import answer_question


class GraphNodeTests(unittest.TestCase):
    def test_answer_question_returns_state_update_on_valid_model_reply(self):
        state = {"secret_id": "moon", "turn": {"text": "Is it in space?"}, "used": 2}
        with patch("twenty.graph.ask_json", return_value=SimpleNamespace(answer="yes")):
            result = answer_question(state)
        self.assertEqual(result["used"], 3)
        self.assertEqual(result["history"], [
            {"who": "you", "text": "Is it in space?"},
            {"who": "host", "text": "yes"},
        ])


if __name__ == "__main__":
    unittest.main()
