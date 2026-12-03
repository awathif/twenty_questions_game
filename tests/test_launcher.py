import os
import socket
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from installer.launcher import get_data_directory, reserve_loopback_socket, resolve_static_directory


class LauncherTests(unittest.TestCase):
    def test_data_directory_honors_player_data_override(self):
        with tempfile.TemporaryDirectory() as folder:
            with patch.dict(os.environ, {"TWENTY_DATA_DIR": folder}, clear=False):
                self.assertEqual(get_data_directory(), Path(folder).resolve())

    def test_launcher_reserves_a_loopback_port(self):
        listener = reserve_loopback_socket()
        try:
            self.assertEqual(listener.getsockname()[0], "127.0.0.1")
            self.assertGreater(listener.getsockname()[1], 0)
        finally:
            listener.close()

    def test_static_assets_are_resolved_from_the_packaged_or_source_tree(self):
        with tempfile.TemporaryDirectory() as folder:
            static = Path(folder) / "public"
            static.mkdir()
            (static / "index.html").write_text("static", encoding="utf-8")
            with patch.dict(os.environ, {"TWENTY_STATIC_DIR": str(static)}, clear=False):
                self.assertEqual(resolve_static_directory(), static.resolve())


if __name__ == "__main__":
    unittest.main()
