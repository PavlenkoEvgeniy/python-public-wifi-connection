"""Regression tests for Tk dialogs.

These tests need a display, so they skip wherever Tk cannot start.
"""

import gc
import logging

import pytest

tk = pytest.importorskip("tkinter")

from public_wifi_portal import dialogs, i18n  # noqa: E402
from public_wifi_portal.update_checker import UpdateInfo  # noqa: E402


@pytest.fixture
def root():
    """Provide a withdrawn Tk root, or skip when Tk is unavailable."""
    try:
        window = tk.Tk()
    except tk.TclError as exc:
        pytest.skip(f"Tk is unavailable: {exc}")
    window.withdraw()
    try:
        yield window
    finally:
        try:
            window.destroy()
        except tk.TclError:
            pass


def _open_about(root):
    """Open the About dialog, skipping when the environment cannot show it."""
    try:
        return dialogs.AboutDialog(root)
    except tk.TclError as exc:
        pytest.skip(f"Tk cannot show a dialog here: {exc}")


def _walk(widget):
    yield widget
    for child in widget.winfo_children():
        yield from _walk(child)


def _image_labels(root):
    labels = []
    for toplevel in root.winfo_children():
        for widget in _walk(toplevel):
            if "image" in widget.keys() and widget.cget("image"):
                labels.append(widget)
    return labels


def _close_dialogs(root):
    for child in list(root.winfo_children()):
        try:
            child.destroy()
        except tk.TclError:
            pass


class TestAboutDialog:
    def test_about_icon_survives_dialog_garbage_collection(self, root):
        dialogs.AboutDialog(root)

        labels = _image_labels(root)
        assert labels, "the About dialog did not create the logo label"
        image_name = labels[0].cget("image")

        gc.collect()
        root.update_idletasks()

        live_images = {str(name) for name in root.tk.call("image", "names")}
        assert image_name in live_images, "the logo image was garbage-collected"
        _close_dialogs(root)

    def test_about_icon_failure_is_logged(self, root, monkeypatch, caplog):
        def broken_icon(size=None):
            raise FileNotFoundError("icon.png is missing")

        monkeypatch.setattr(dialogs, "load_icon_image", broken_icon)

        with caplog.at_level(logging.WARNING, logger=dialogs.logger.name):
            _open_about(root)

        assert "Could not load the About dialog icon" in caplog.text
        assert _image_labels(root) == []
        _close_dialogs(root)

    def test_about_uses_russian_catalog(self, root):
        i18n.set_language("ru")
        _open_about(root)
        titles = [child.title() for child in root.winfo_children()]
        assert any("Public Wi-Fi Portal" in title for title in titles)
        _close_dialogs(root)


class TestUpdateDialog:
    def test_update_dialog_opens_direct_download(self, root, monkeypatch):
        i18n.set_language("en")
        opened = []
        monkeypatch.setattr(
            dialogs.webbrowser, "open", lambda url: opened.append(url) or True
        )
        info = UpdateInfo(
            version="9.0.0",
            download_url="https://example.com/PublicWifiPortal-linux.deb",
            release_url="https://example.com/release",
        )

        dialog = dialogs.UpdateDialog(root, info)
        root.update_idletasks()

        assert dialog.download_button.cget("text") == "Download"
        dialog._download()

        assert opened == ["https://example.com/PublicWifiPortal-linux.deb"]
        _close_dialogs(root)

    def test_update_dialog_insecure_url_and_failed_open(self, root, monkeypatch, caplog):
        opened = []
        monkeypatch.setattr(
            dialogs.webbrowser, "open", lambda url: opened.append(url) or False
        )
        info = UpdateInfo(
            version="9.0.0",
            download_url="http://insecure/x",
            release_url="https://example/release",
        )
        dialog = dialogs.UpdateDialog(root, info)
        with caplog.at_level(logging.WARNING, logger=dialogs.logger.name):
            dialog._download()
        assert opened == ["https://example/release"]
        assert "Could not open the download page" in caplog.text
        _close_dialogs(root)


class TestMessageDialog:
    def test_message_dialog_survives_deleted_window(self, root, monkeypatch):
        def raise_deleted(self, *args, **kwargs):
            raise tk.TclError(
                'window ".!toplevel" was deleted before its visibility changed'
            )

        monkeypatch.setattr(tk.Misc, "winfo_ismapped", lambda self: False)
        monkeypatch.setattr(tk.Misc, "wait_visibility", raise_deleted)

        dialogs.ErrorDialog.show_info("Finished", "All done", parent=root)

    def test_message_dialogs_info_warning_error(self, root, monkeypatch):
        monkeypatch.setattr(tk.Misc, "winfo_ismapped", lambda self: True)
        dialogs.ErrorDialog.show_info("Info", "Text", parent=root)
        dialogs.ErrorDialog.show_warning("Warning", "Careful", parent=root)
        dialogs.ErrorDialog.show_error("Error", "Broken", parent=root)
        _close_dialogs(root)
