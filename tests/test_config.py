from __future__ import annotations

import os
import tempfile
import unittest
from pathlib import Path

from apple_books_highlights.config import load_config, save_config
from apple_books_highlights.models import AppConfig


class ConfigTests(unittest.TestCase):
    def test_save_and_load_json_config(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            cfg_path = Path(tmp) / "nested" / "config.json"
            save_config(AppConfig(account="iCloud", folder="Books, Notes"), cfg_path)
            loaded = load_config(cfg_path)

        self.assertEqual(loaded, AppConfig(account="iCloud", folder="Books, Notes"))

    def test_corrupted_json_returns_none(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            cfg_path = Path(tmp) / "config.json"
            cfg_path.write_text("{broken json", encoding="utf-8")
            self.assertIsNone(load_config(cfg_path))

    def test_legacy_config_conf_fallback(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            base = Path(tmp)
            legacy = base / "config.conf"
            legacy.write_text("iCloud\nBooks\n", encoding="utf-8")
            prev_cwd = os.getcwd()
            try:
                os.chdir(base)
                loaded = load_config(base / "nonexistent.json")
            finally:
                os.chdir(prev_cwd)

        self.assertEqual(loaded, AppConfig(account="iCloud", folder="Books"))


if __name__ == "__main__":
    unittest.main()
