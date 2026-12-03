import unittest
from unittest.mock import patch

from twenty import llm


class LlmTests(unittest.TestCase):
    def tearDown(self):
        llm.get_llm.cache_clear()

    def test_chat_client_receives_configured_key_and_model(self):
        llm.get_llm.cache_clear()
        with patch("twenty.llm.openai_settings", return_value={"api_key": "test-key", "model": "test-model"}), \
             patch("twenty.llm.ChatOpenAI") as client:
            llm.get_llm()
        client.assert_called_once_with(model="test-model", api_key="test-key", temperature=1)


if __name__ == "__main__":
    unittest.main()
