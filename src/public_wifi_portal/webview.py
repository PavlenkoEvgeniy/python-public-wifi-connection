"""Open the captive portal sign-in page in a WebKit2GTK window.

This file is self-contained on purpose: it only imports PyGObject inside
``load_webkit`` and is launched by the system Python, which provides
``python3-gi`` and ``gir1.2-webkit2-4.1`` on Ubuntu. The Tkinter application
runs it as a separate process so the Tk and GTK main loops never mix.
"""

import sys
from typing import Callable, List, Optional

ESCAPE_KEYVAL = 65307


def load_webkit():  # pragma: no cover - requires system PyGObject/WebKit2GTK
    """Import Gtk and WebKit2, raising when the system packages are missing."""
    import gi

    gi.require_version("Gtk", "3.0")
    gi.require_version("WebKit2", "4.1")
    from gi.repository import Gtk, WebKit2

    return Gtk, WebKit2


def main(
    argv: Optional[List[str]] = None,
    load_webkit: Callable = load_webkit,
) -> int:
    """Show a window with the given URL loaded; returns a process exit code."""
    args = list(sys.argv[1:] if argv is None else argv)
    if not args:
        print("usage: webview.py <url> [title]", file=sys.stderr)
        return 2

    url = args[0]
    title = args[1] if len(args) > 1 else "Public Wi-Fi Portal"
    try:
        Gtk, WebKit2 = load_webkit()
    except Exception as exc:
        print(f"webview unavailable: {exc}", file=sys.stderr)
        return 1

    window = Gtk.Window()
    window.set_title(title)
    window.set_default_size(1000, 720)

    view = WebKit2.WebView()
    view.load_uri(url)
    window.add(view)

    def on_destroy(_widget) -> None:
        Gtk.main_quit()

    def on_key_press(_widget, event) -> bool:
        if getattr(event, "keyval", None) == ESCAPE_KEYVAL:
            window.destroy()
            return True
        return False

    window.connect("destroy", on_destroy)
    window.connect("key-press-event", on_key_press)
    window.show_all()
    Gtk.main()
    return 0


if __name__ == "__main__":  # pragma: no cover - exercised via subprocess
    sys.exit(main())
