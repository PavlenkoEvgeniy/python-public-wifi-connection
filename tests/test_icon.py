"""Tests for loading the bundled application icon."""

import sys

from PIL import Image

from public_wifi_portal import icon


class TestIconPath:
    """Icon path works for source and frozen builds."""

    def test_source_path_exists(self):
        assert icon.get_icon_path().endswith("public_wifi_portal/icon.png")

    def test_frozen_path_uses_meipass(self, monkeypatch, tmp_path):
        monkeypatch.setattr(sys, "frozen", True, raising=False)
        monkeypatch.setattr(sys, "_MEIPASS", str(tmp_path), raising=False)
        assert icon.get_icon_path() == str(
            tmp_path / "public_wifi_portal" / "icon.png"
        )


class TestLoadIcon:
    """Icon loads as RGBA and resizes on demand."""

    def test_loads_without_resize(self):
        image = icon.load_icon_image()
        assert image.mode == "RGBA"
        assert image.size == (256, 256)

    def test_same_size_skips_resize(self):
        image = icon.load_icon_image(256)
        assert image.size == (256, 256)

    def test_resizes_to_requested_size(self):
        image = icon.load_icon_image(64)
        assert image.size == (64, 64)
        assert isinstance(image, Image.Image)
