"""Tests for UI font selection."""

import tkinter

from public_wifi_portal import uifonts


class FakeRoot:
    def __init__(self, fail_on=None):
        self.calls = []
        self.fail_on = fail_on

    class Tk:
        def __init__(self, parent):
            self.parent = parent

        def call(self, *args):
            self.parent.calls.append(args)
            if self.parent.fail_on and self.parent.fail_on in args:
                raise tkinter.TclError("font not found")

    @property
    def tk(self):
        return self.Tk(self)


class TestUiFont:
    def test_default_family_without_weight(self):
        uifonts._active_family = "Arial"
        assert uifonts.ui_font(10) == ("Arial", 10)

    def test_with_weight(self):
        uifonts._active_family = "Arial"
        assert uifonts.ui_font(12, "bold") == ("Arial", 12, "bold")


class TestApplyUiFamily:
    def test_empty_candidates_resets_default(self, monkeypatch):
        monkeypatch.setattr(uifonts, "_active_family", "DejaVu Sans")
        assert uifonts.apply_ui_family(FakeRoot(), []) is None
        assert uifonts._active_family == "Arial"

    def test_applies_first_installed_candidate(self, monkeypatch):
        monkeypatch.setattr(
            uifonts.tkfont,
            "families",
            lambda root=None: ["DejaVu Sans", "Noto Sans", "Arial"],
        )
        root = FakeRoot()
        assert (
            uifonts.apply_ui_family(root, ["Missing Font", "noto sans", "DejaVu Sans"])
            == "Noto Sans"
        )
        assert uifonts._active_family == "Noto Sans"
        assert root.calls
        assert root.calls[0][:4] == ("font", "configure", "TkDefaultFont", "-family")

    def test_no_installed_candidate_resets_default(self, monkeypatch):
        monkeypatch.setattr(uifonts.tkfont, "families", lambda root=None: ["Arial"])
        root = FakeRoot()
        assert uifonts.apply_ui_family(root, ["Missing Font"]) is None
        assert uifonts._active_family == "Arial"

    def test_fonts_enumeration_error_is_handled(self, monkeypatch):
        def broken(root=None):
            raise tkinter.TclError("no display")

        monkeypatch.setattr(uifonts.tkfont, "families", broken)
        assert uifonts.apply_ui_family(FakeRoot(), ["Noto Sans"]) is None

    def test_configuration_error_on_one_named_font_is_ignored(self, monkeypatch):
        monkeypatch.setattr(uifonts.tkfont, "families", lambda root=None: ["Noto Sans"])
        root = FakeRoot(fail_on="TkMenuFont")
        assert uifonts.apply_ui_family(root, ["Noto Sans"]) == "Noto Sans"
        assert root.calls[-1][:4] == ("font", "configure", "TkTooltipFont", "-family")
