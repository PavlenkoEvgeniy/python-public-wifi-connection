"""Tests for the standalone WebKit sign-in window helper."""

from public_wifi_portal import webview


class FakeSignalWidget:
    def __init__(self):
        self.handlers = {}
        self.destroyed = False

    def connect(self, signal, callback):
        self.handlers[signal] = callback

    def show_all(self):
        self.shown = True


class FakeWindow(FakeSignalWidget):
    def __init__(self):
        super().__init__()
        self.title = None
        self.size = None
        self.child = None

    def set_title(self, title):
        self.title = title

    def set_default_size(self, width, height):
        self.size = (width, height)

    def add(self, widget):
        self.child = widget

    def destroy(self):
        self.destroyed = True
        self.handlers["destroy"](self)


class FakeView(FakeSignalWidget):
    def __init__(self):
        super().__init__()
        self.uri = None

    def load_uri(self, uri):
        self.uri = uri


class FakeGtk:
    def __init__(self):
        self.window = FakeWindow()
        self.main_quit_called = False
        self.main_called = False

    def Window(self):
        return self.window

    def main(self):
        self.main_called = True

    def main_quit(self):
        self.main_quit_called = True


class FakeWebKit2:
    def __init__(self):
        self.view = FakeView()

    def WebView(self):
        return self.view


class FakeEvent:
    def __init__(self, keyval):
        self.keyval = keyval


class TestWebviewMain:
    """The helper builds the window, loads the URL and handles keys."""

    def test_opens_url_with_title(self):
        gtk = FakeGtk()
        webkit = FakeWebKit2()

        def loader():
            return gtk, webkit

        code = webview.main(
            ["http://portal.example/login", "Sign in"], load_webkit=loader
        )
        assert code == 0
        window = gtk.window
        assert window.title == "Sign in"
        assert window.size == (1000, 720)
        assert window.child is webkit.view
        assert webkit.view.uri == "http://portal.example/login"
        assert window.shown is True
        assert gtk.main_called is True

        # Escape closes the window; other keys are ignored.
        key_handler = window.handlers["key-press-event"]
        assert key_handler(window, FakeEvent(1)) is False
        assert not window.destroyed
        assert key_handler(window, FakeEvent(webview.ESCAPE_KEYVAL)) is True
        assert window.destroyed
        assert gtk.main_quit_called is True

    def test_missing_title_uses_default(self):
        gtk = FakeGtk()
        webkit = FakeWebKit2()
        webview.main(["http://portal"], load_webkit=lambda: (gtk, webkit))
        assert gtk.window.title == "Public Wi-Fi Portal"

    def test_missing_url_prints_usage(self, capsys):
        assert webview.main([], load_webkit=lambda: (FakeGtk(), FakeWebKit2())) == 2
        assert "usage:" in capsys.readouterr().err

    def test_missing_webkit_returns_error(self, capsys):
        def broken_loader():
            raise ImportError("no gi")

        assert webview.main(["http://portal"], load_webkit=broken_loader) == 1
        assert "webview unavailable" in capsys.readouterr().err

    def test_default_argv_reads_sys_argv(self, monkeypatch):
        gtk = FakeGtk()
        webkit = FakeWebKit2()
        monkeypatch.setattr(
            webview.sys,
            "argv",
            ["webview.py", "http://portal", "My Title"],
        )
        assert webview.main(load_webkit=lambda: (gtk, webkit)) == 0
        assert gtk.window.title == "My Title"
        assert webkit.view.uri == "http://portal"
