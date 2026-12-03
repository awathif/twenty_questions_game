import json
import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from twenty.settings import get_setting, player_data_dir, save_player_settings, settings_file_path


class PlayerSettingsTests(unittest.TestCase):
    def test_environment_value_precedes_saved_settings_and_empty_env_falls_back(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "settings.json"
            with patch.dict(os.environ, {"TWENTY_SETTINGS_PATH": str(path), "OPENAI_API_KEY": ""}, clear=False):
                save_player_settings({"OPENAI_API_KEY": "saved-key", "OPENAI_MODEL": "gpt-4o-mini"})
                self.assertEqual(get_setting("OPENAI_API_KEY"), "saved-key")
                os.environ["OPENAI_API_KEY"] = "developer-env-key"
                self.assertEqual(get_setting("OPENAI_API_KEY"), "developer-env-key")

    def test_settings_save_merges_existing_fields_and_uses_private_data_dir(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "private" / "settings.json"
            with patch.dict(os.environ, {"TWENTY_SETTINGS_PATH": str(path), "TWENTY_DATA_DIR": folder}, clear=False):
                save_player_settings({"OPENAI_API_KEY": "sample", "OPENAI_MODEL": "gpt-test"})
                save_player_settings({"EMAIL_ADDRESS": "player@example.test"})
                loaded = json.loads(path.read_text(encoding="utf-8"))
                self.assertEqual(loaded["OPENAI_API_KEY"], "sample")
                self.assertEqual(loaded["EMAIL_ADDRESS"], "player@example.test")
                self.assertEqual(player_data_dir(), Path(folder))
                self.assertEqual(settings_file_path(), path)


if __name__ == "__main__":
    unittest.main()
