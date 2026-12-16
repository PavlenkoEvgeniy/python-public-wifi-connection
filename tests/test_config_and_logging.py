"""Tests for configuration helpers and logging setup."""

import logging
import os
import sys

from public_wifi_portal import config, logging_config


class TestConfig:
    def test_get_app_dir_source(self):
        path = config.get_app_dir()
        assert path.endswith("public_wifi_portal")

    def test_get_app_dir_frozen(self, monkeypatch):
        monkeypatch.setattr(sys, "frozen", True, raising=False)
        monkeypatch.setattr(sys, "executable", "/opt/app/PublicWifiPortal")
        assert config.get_app_dir() == "/opt/app"

    def test_resource_path_uses_meipass(self, monkeypatch, tmp_path):
        monkeypatch.setattr(sys, "_MEIPASS", str(tmp_path), raising=False)
        assert config.resource_path("locales/en.json") == str(
            tmp_path / "locales" / "en.json"
        )

    def test_resource_path_without_meipass(self, monkeypatch, tmp_path):
        monkeypatch.delattr(sys, "_MEIPASS", raising=False)
        monkeypatch.chdir(tmp_path)
        assert config.resource_path("x.txt") == os.path.join(str(tmp_path), "x.txt")


class TestLogging:
    def test_setup_with_file_and_stdout(self, tmp_path):
        log_file = tmp_path / "app.log"
        logging_config.setup_logging(logging.INFO, str(log_file))
        logging.getLogger("test").info("hello")
        for handler in logging.getLogger().handlers:
            handler.flush()
        assert "hello" in log_file.read_text(encoding="utf-8")
        logging.getLogger().handlers.clear()

    def test_setup_without_file(self):
        logging_config.setup_logging(logging.INFO, None)
        assert logging.getLogger().handlers
        logging.getLogger().handlers.clear()

    def test_setup_without_stdout_or_file_uses_null_handler(self, monkeypatch):
        monkeypatch.setattr(sys, "stdout", None)
        logging_config.setup_logging(logging.INFO, None)
        handlers = logging.getLogger().handlers
        assert any(isinstance(h, logging.NullHandler) for h in handlers)
        logging.getLogger().handlers.clear()

    def test_get_logger_returns_named_logger(self):
        assert logging_config.get_logger("some.name").name == "some.name"
