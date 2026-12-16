"""Tkinter main window for Public Wi-Fi Portal."""

import logging
import queue
import threading
import time
import tkinter as tk
from tkinter import ttk
from typing import Callable, Optional

from PIL import ImageTk

from . import __version__
from .config import config
from .dialogs import AboutDialog, ErrorDialog, UpdateDialog
from .i18n import (
    LANGUAGES,
    detect_system_language,
    get_language,
    language_info,
    set_language,
    tr,
    validate_language,
)
from .icon import load_icon_image
from .login_opener import (
    LoginHandle,
    open_in_browser,
    open_login_page,
    embedded_webview_available,
)
from .portal import NetworkState, PortalStatus, detect_portal
from .positioning import center_on_screen
from .settings_store import load_settings, save_settings
from .uifonts import apply_ui_family, ui_font
from .update_checker import UpdateInfo, check_for_update
from .wifi_info import WifiConnection, get_wifi_connection

logger = logging.getLogger(__name__)

# Palette
BG = "#f3f6fb"
CARD = "#ffffff"
BORDER = "#dbe3ef"
TEXT = "#0f172a"
MUTED = "#64748b"
PRIMARY = "#2563eb"
PRIMARY_ACTIVE = "#1d4ed8"
DISABLED = "#cbd5e1"
MENU_HOVER = "#e2e8f0"

_STATE_COLORS = {
    NetworkState.ONLINE: ("#15803d", "#dcfce7"),
    NetworkState.PORTAL: ("#b45309", "#fef3c7"),
    NetworkState.OFFLINE: ("#b91c1c", "#fee2e2"),
}
_CHECKING_COLORS = ("#1d4ed8", "#dbeafe")


class PortalApp:
    """Main application window: detect the captive portal and open its login."""

    def __init__(
        self,
        root: tk.Tk,
        *,
        detect_fn: Callable[[], PortalStatus] = detect_portal,
        wifi_fn: Callable[[], Optional[WifiConnection]] = get_wifi_connection,
        open_login_fn: Callable[[str, str], LoginHandle] = open_login_page,
        open_browser_fn: Callable[[str], bool] = open_in_browser,
        webview_available_fn: Callable[[], bool] = embedded_webview_available,
        update_check_fn: Callable[[], Optional[UpdateInfo]] = check_for_update,
        start_checks: bool = True,
    ) -> None:
        """Initialize the application window.

        Args:
            root: Tkinter root window.
            detect_fn: Network probe function returning PortalStatus.
            wifi_fn: Returns the current Wi-Fi connection or None.
            open_login_fn: Opens the sign-in page and returns a LoginHandle.
            open_browser_fn: Opens a URL in the system browser.
            webview_available_fn: Reports whether the embedded WebKit is usable.
            update_check_fn: Queries the latest release.
            start_checks: Start the first connectivity check immediately.
        """
        self.root = root
        self._detect_fn = detect_fn
        self._wifi_fn = wifi_fn
        self._open_login_fn = open_login_fn
        self._open_browser_fn = open_browser_fn
        self._webview_available_fn = webview_available_fn
        self._update_check_fn = update_check_fn

        self.settings = load_settings()
        language = validate_language(
            self.settings.get("language") or detect_system_language()
        )
        set_language(language)
        apply_ui_family(self.root, language_info(language).preferred_fonts)

        self._events: "queue.Queue[tuple]" = queue.Queue()
        self._status: Optional[PortalStatus] = None
        self._wifi: Optional[WifiConnection] = None
        self._checking = False
        self._closing = False
        self._auto_checks = start_checks
        self._auto_opened_url: Optional[str] = None
        self._login_handle: Optional[LoginHandle] = None
        self._poll_after_id: Optional[str] = None
        self._check_after_id: Optional[str] = None
        self._update_check_running = False
        self._window_icon = None
        self._header_icon = None

        self._setup_window()
        self._set_window_icon()
        self._create_vars()
        self._create_menu()
        self._create_widgets()
        self._render_status(None, None)
        self._render_wifi(None)

        self.root.protocol("WM_DELETE_WINDOW", self._on_close)
        center_on_screen(self.root, config.window_width, config.window_height)
        self._poll_after_id = self.root.after(
            config.poll_interval_ms, self._poll_events
        )
        if start_checks:
            self.check_now()
            self.root.after(
                config.update_check_startup_delay_ms, self._maybe_check_updates
            )
        logger.info("UI initialized")

    # --- Construction ---

    def _setup_window(self) -> None:
        """Configure the main window and ttk styles."""
        self.root.title(f"{config.name} v{config.version}")
        self.root.configure(bg=BG)
        self.root.geometry(f"{config.window_width}x{config.window_height}")
        self.root.minsize(config.min_window_width, config.min_window_height)

        style = ttk.Style(self.root)
        style.theme_use("clam")
        style.configure(".", background=BG, foreground=TEXT, font=ui_font(10))
        style.configure("TFrame", background=BG)
        style.configure("TLabel", background=BG, foreground=TEXT, font=ui_font(10))
        style.configure("Card.TLabel", background=CARD, foreground=TEXT)
        style.configure("Muted.Card.TLabel", background=CARD, foreground=MUTED)
        style.configure("Title.TLabel", background=BG, foreground=TEXT, font=ui_font(18, "bold"))
        style.configure("Subtitle.TLabel", background=BG, foreground=MUTED, font=ui_font(10))
        style.configure("Card.TCheckbutton", background=CARD, foreground=TEXT, font=ui_font(10))
        style.map("Card.TCheckbutton", background=[("active", CARD)])
        style.configure("TButton", padding=(12, 7), font=ui_font(10))
        style.configure(
            "Primary.TButton",
            padding=(14, 8),
            font=ui_font(10, "bold"),
            background=PRIMARY,
            foreground="#ffffff",
            borderwidth=0,
        )
        style.map(
            "Primary.TButton",
            background=[("active", PRIMARY_ACTIVE), ("disabled", DISABLED)],
            foreground=[("disabled", "#f8fafc")],
        )

    def _set_window_icon(self) -> None:
        """Set the window and taskbar icon from the bundled PNG."""
        try:
            self._window_icon = ImageTk.PhotoImage(load_icon_image(256))
            self.root.iconphoto(True, self._window_icon)
        except Exception as exc:
            logger.warning("Could not set the window icon: %s", exc)

    def _create_vars(self) -> None:
        """Create Tk variables with default values."""
        self.language_var = tk.StringVar(value=get_language())
        self.auto_open_var = tk.BooleanVar(value=bool(self.settings.get("auto_open", True)))
        self.check_updates_var = tk.BooleanVar(
            value=bool(self.settings.get("check_updates", True))
        )
        self.url_var = tk.StringVar(value=tr("portal.url_empty"))
        self.status_var = tk.StringVar(value=tr("status.ready"))
        self.last_check_var = tk.StringVar(value=tr("status.last_check_never"))

    def _create_menu(self) -> None:
        """Create the in-window menu bar (Tk's native menu is hidden on Wayland).

        The items are flat text labels that post a regular Tk menu below them,
        so the bar reads as a menu rather than as a row of buttons.
        """
        menubar = tk.Frame(self.root, bg=BG)
        menubar.pack(fill=tk.X, padx=10, pady=(8, 0))

        self._file_menu = tk.Menu(self.root, tearoff=0)
        language_menu = tk.Menu(self._file_menu, tearoff=0)
        for language in LANGUAGES:
            language_menu.add_radiobutton(
                label=language.native_name,
                variable=self.language_var,
                value=language.code,
                command=self._on_language_selected,
            )
        self._file_menu.add_cascade(label=tr("menu.file.language"), menu=language_menu)
        self._file_menu.add_separator()
        self._file_menu.add_command(label=tr("menu.file.exit"), command=self._on_close)
        self.file_menu_button = self._add_menu_button(
            menubar, tr("menu.file"), self._file_menu
        )

        self._help_menu = tk.Menu(self.root, tearoff=0)
        self._help_menu.add_command(
            label=tr("menu.help.check_updates"), command=self.check_updates_now
        )
        self._help_menu.add_checkbutton(
            label=tr("menu.help.check_updates_auto"),
            variable=self.check_updates_var,
            command=self._on_check_updates_toggle,
        )
        self._help_menu.add_separator()
        self._help_menu.add_command(label=tr("menu.help.about"), command=self.show_about)
        self.help_menu_button = self._add_menu_button(
            menubar, tr("menu.help"), self._help_menu
        )

    def _add_menu_button(self, parent: tk.Frame, text: str, menu: tk.Menu) -> tk.Label:
        """Create one flat menu-bar title that posts ``menu`` when clicked."""
        button = tk.Label(
            parent,
            text=text,
            bg=BG,
            fg=TEXT,
            font=ui_font(10),
            padx=10,
            pady=5,
            cursor="hand2",
            borderwidth=0,
            highlightthickness=0,
        )
        button.pack(side=tk.LEFT)
        button.bind(
            "<Button-1>", lambda _event, m=menu, b=button: self._post_menu(m, b)
        )
        button.bind("<Enter>", lambda _event, b=button: b.configure(bg=MENU_HOVER))
        button.bind("<Leave>", lambda _event, b=button: b.configure(bg=BG))
        return button

    @staticmethod
    def _post_menu(menu: tk.Menu, button: tk.Label) -> None:
        """Post a dropdown menu directly below its menu-bar title."""
        try:
            menu.tk_popup(
                button.winfo_rootx(), button.winfo_rooty() + button.winfo_height()
            )
        finally:
            menu.grab_release()

    def _create_widgets(self) -> None:
        """Create the header, status card, portal card and footer."""
        content = tk.Frame(self.root, bg=BG)
        content.pack(fill=tk.BOTH, expand=True, padx=20, pady=(12, 8))
        content.columnconfigure(0, weight=1)

        self._create_header(content)
        self._create_status_card(content)
        self._create_portal_card(content)
        self._create_footer()

    def _create_header(self, parent: tk.Frame) -> None:
        """Create the icon, title and subtitle row."""
        header = tk.Frame(parent, bg=BG)
        header.grid(row=0, column=0, sticky="ew", pady=(0, 14))

        try:
            photo = ImageTk.PhotoImage(load_icon_image(56))
            self._header_icon = photo
            icon_label = tk.Label(header, image=photo, bg=BG, borderwidth=0)
            icon_label.pack(side=tk.LEFT, padx=(0, 12))
        except Exception as exc:
            logger.warning("Could not load the header icon: %s", exc)

        titles = tk.Frame(header, bg=BG)
        titles.pack(side=tk.LEFT, fill=tk.X, expand=True)
        ttk.Label(titles, text=config.name, style="Title.TLabel").pack(anchor=tk.W)
        ttk.Label(titles, text=tr("app.subtitle"), style="Subtitle.TLabel").pack(
            anchor=tk.W, pady=(2, 0)
        )

    def _create_status_card(self, parent: tk.Frame) -> None:
        """Create the network state card."""
        card = tk.Frame(
            parent, bg=CARD, highlightbackground=BORDER, highlightthickness=1
        )
        card.grid(row=1, column=0, sticky="ew", pady=(0, 14))

        inner = tk.Frame(card, bg=CARD)
        inner.pack(fill=tk.X, padx=20, pady=18)

        top = tk.Frame(inner, bg=CARD)
        top.pack(fill=tk.X)
        self.state_badge = tk.Label(
            top, text="", font=ui_font(13, "bold"), padx=12, pady=6
        )
        self.state_badge.pack(side=tk.LEFT)
        self.wifi_label = tk.Label(
            top,
            text=tr("wifi.not_connected"),
            font=ui_font(10),
            bg=CARD,
            fg=MUTED,
            anchor="e",
        )
        self.wifi_label.pack(side=tk.RIGHT)

        self.state_detail = tk.Label(
            inner,
            text=tr("status.checking_detail"),
            font=ui_font(10),
            bg=CARD,
            fg=MUTED,
            anchor="w",
            justify=tk.LEFT,
            wraplength=640,
        )
        self.state_detail.pack(fill=tk.X, pady=(12, 0))

    def _create_portal_card(self, parent: tk.Frame) -> None:
        """Create the sign-in page card with its actions."""
        card = tk.Frame(
            parent, bg=CARD, highlightbackground=BORDER, highlightthickness=1
        )
        card.grid(row=2, column=0, sticky="ew")

        inner = tk.Frame(card, bg=CARD)
        inner.pack(fill=tk.X, padx=20, pady=18)

        tk.Label(
            inner,
            text=tr("portal.title"),
            font=ui_font(11, "bold"),
            bg=CARD,
            fg=TEXT,
            anchor="w",
        ).pack(fill=tk.X)

        self.url_entry = ttk.Entry(
            inner, textvariable=self.url_var, state="readonly", font=ui_font(10)
        )
        self.url_entry.pack(fill=tk.X, pady=(8, 6))

        embedded = False
        try:
            embedded = bool(self._webview_available_fn())
        except Exception as exc:
            logger.warning("Could not check WebKit availability: %s", exc)
        self.portal_hint = tk.Label(
            inner,
            text=tr("portal.hint_embedded" if embedded else "portal.hint_browser"),
            font=ui_font(9),
            bg=CARD,
            fg=MUTED,
            anchor="w",
            justify=tk.LEFT,
            wraplength=640,
        )
        self.portal_hint.pack(fill=tk.X)

        buttons = tk.Frame(inner, bg=CARD)
        buttons.pack(fill=tk.X, pady=(14, 0))
        self.login_button = ttk.Button(
            buttons,
            text=tr("action.open_login"),
            style="Primary.TButton",
            command=self.open_login_page,
        )
        self.login_button.pack(side=tk.LEFT)
        self.browser_button = ttk.Button(
            buttons,
            text=tr("action.open_browser"),
            command=self.open_in_browser,
        )
        self.browser_button.pack(side=tk.LEFT, padx=(8, 0))
        self.check_button = ttk.Button(
            buttons,
            text=tr("action.check_now"),
            command=self.check_now_manual,
        )
        self.check_button.pack(side=tk.RIGHT)

        self.auto_open_check = ttk.Checkbutton(
            inner,
            text=tr("settings.auto_open"),
            variable=self.auto_open_var,
            style="Card.TCheckbutton",
            command=self._on_auto_open_toggle,
        )
        self.auto_open_check.pack(anchor=tk.W, pady=(14, 0))

    def _create_footer(self) -> None:
        """Create the last-check and status footer."""
        footer = tk.Frame(self.root, bg=BG)
        footer.pack(fill=tk.X, padx=20, pady=(0, 12))
        tk.Label(
            footer,
            textvariable=self.last_check_var,
            font=ui_font(9),
            bg=BG,
            fg=MUTED,
        ).pack(side=tk.LEFT)
        tk.Label(
            footer,
            textvariable=self.status_var,
            font=ui_font(9),
            bg=BG,
            fg=MUTED,
        ).pack(side=tk.RIGHT)

    # --- Rendering ---

    def _render_status(
        self, status: Optional[PortalStatus], wifi: Optional[WifiConnection]
    ) -> None:
        """Update the state badge, detail text, portal URL and action buttons."""
        if status is None:
            state_text = tr("status.checking")
            detail_text = tr("status.checking_detail")
            foreground, background = _CHECKING_COLORS
            portal_url = None
            self.check_button.config(state=tk.DISABLED)
        else:
            if status.state is NetworkState.ONLINE:
                state_text = tr("status.online")
                detail_text = tr("status.online_detail")
            elif status.state is NetworkState.PORTAL:
                state_text = tr("status.portal")
                detail_text = tr("status.portal_detail")
            else:
                state_text = tr("status.offline")
                detail_text = tr("status.offline_detail")
            foreground, background = _STATE_COLORS[status.state]
            portal_url = status.portal_url if status.needs_login else None
            self.check_button.config(state=tk.NORMAL)

        self.state_badge.config(text=state_text, fg=foreground, bg=background)
        self.state_detail.config(text=detail_text)
        self.url_var.set(portal_url or tr("portal.url_empty"))

        action_state = tk.NORMAL if portal_url else tk.DISABLED
        self.login_button.config(state=action_state)
        self.browser_button.config(state=action_state)
        self._render_wifi(wifi)

    def _render_wifi(self, wifi: Optional[WifiConnection]) -> None:
        """Update the Wi-Fi connection line."""
        if wifi is None:
            text = tr("wifi.not_connected")
        elif wifi.ssid:
            text = tr("wifi.connected", ssid=wifi.ssid, interface=wifi.interface)
        else:
            text = tr("wifi.connected_unknown_ssid", interface=wifi.interface)
        self.wifi_label.config(text=text)

    # --- Connectivity checks ---

    def check_now_manual(self) -> None:
        """Run a connectivity check requested by the user."""
        self.check_now(manual=True)

    def check_now(self, manual: bool = False) -> Optional[threading.Thread]:
        """Start a background connectivity check; returns the worker thread."""
        if self._closing or self._checking:
            return None
        self._checking = True
        if manual:
            self.status_var.set(tr("status.checking"))
        worker = threading.Thread(target=self._check_worker, daemon=True)
        worker.start()
        return worker

    def _check_worker(self) -> None:
        """Probe the network off the UI thread and report through the queue."""
        try:
            status = self._detect_fn()
        except Exception as exc:
            logger.info("Portal check failed: %s", exc)
            status = PortalStatus(NetworkState.OFFLINE, detail=str(exc))

        wifi: Optional[WifiConnection] = None
        try:
            wifi = self._wifi_fn()
        except Exception as exc:
            logger.debug("Wi-Fi info failed: %s", exc)

        self._events.put(("status", status, wifi))

    def _auto_check(self) -> None:
        """Timer callback for the periodic check."""
        self._check_after_id = None
        self.check_now(manual=False)

    def _poll_events(self) -> None:
        """Process worker events on the Tk main thread."""
        if self._closing:
            return
        try:
            while True:
                event = self._events.get_nowait()
                self._handle_event(event)
        except queue.Empty:
            pass
        self._poll_after_id = self.root.after(
            config.poll_interval_ms, self._poll_events
        )

    def _handle_event(self, event: tuple) -> None:
        """Dispatch one queued worker event."""
        tag = event[0]
        if tag == "status":
            self._handle_status(event[1], event[2])
        elif tag == "update":
            self._on_update_result(event[1], event[2], event[3])

    def _handle_status(
        self, status: PortalStatus, wifi: Optional[WifiConnection]
    ) -> None:
        """Apply a finished connectivity check to the UI."""
        self._checking = False
        self._status = status
        self._wifi = wifi
        self._render_status(status, wifi)
        self.last_check_var.set(tr("status.last_check", time=time.strftime("%H:%M:%S")))
        self.status_var.set(tr("status.ready"))

        if status.state is NetworkState.ONLINE:
            self._auto_opened_url = None
            self._close_login_handle()
        elif status.state is NetworkState.PORTAL and status.portal_url:
            if (
                self.auto_open_var.get()
                and status.portal_url != self._auto_opened_url
            ):
                self._auto_opened_url = status.portal_url
                self.open_login_page()

        self._schedule_next_check(status)

    def _schedule_next_check(self, status: PortalStatus) -> None:
        """Schedule the next automatic check according to the current state."""
        if not self._auto_checks or self._closing:
            return
        if self._check_after_id is not None:
            self.root.after_cancel(self._check_after_id)
            self._check_after_id = None
        interval = (
            config.online_check_interval_ms
            if status.state is NetworkState.ONLINE
            else config.check_interval_ms
        )
        self._check_after_id = self.root.after(interval, self._auto_check)

    # --- Sign-in page actions ---

    def open_login_page(self) -> None:
        """Open the detected sign-in page in the embedded window or browser."""
        status = self._status
        if status is None or not status.portal_url:
            return
        if self._login_handle is not None and self._login_handle.is_running():
            return

        title = f"{config.name} — {tr('portal.title')}"
        handle = self._open_login_fn(status.portal_url, title)
        self._login_handle = handle

        if handle.kind == "webview":
            self.status_var.set(tr("status.opened_webview"))
        elif handle.kind == "browser":
            self.status_var.set(tr("status.opened_browser"))
        else:
            self.status_var.set(tr("status.open_failed"))
            ErrorDialog.show_warning(
                tr("dialog.open_failed.title"),
                tr("dialog.open_failed.message", url=status.portal_url),
                parent=self.root,
            )

    def open_in_browser(self) -> None:
        """Open the detected sign-in page in the system browser."""
        status = self._status
        if status is None or not status.portal_url:
            return
        if self._open_browser_fn(status.portal_url):
            self.status_var.set(tr("status.opened_browser"))
        else:
            self.status_var.set(tr("status.open_failed"))
            ErrorDialog.show_warning(
                tr("dialog.open_failed.title"),
                tr("dialog.open_failed.message", url=status.portal_url),
                parent=self.root,
            )

    def _close_login_handle(self) -> None:
        """Close the embedded sign-in window when it is no longer needed."""
        if self._login_handle is not None:
            self._login_handle.close()
            self._login_handle = None

    # --- Settings and menus ---

    def _persist_settings(self) -> None:
        """Save the current UI settings."""
        self.settings = {
            "language": self.language_var.get(),
            "auto_open": bool(self.auto_open_var.get()),
            "check_updates": bool(self.check_updates_var.get()),
        }
        save_settings(self.settings)

    def _on_auto_open_toggle(self) -> None:
        self._persist_settings()

    def _on_check_updates_toggle(self) -> None:
        self._persist_settings()

    def _on_language_selected(self) -> None:
        """Save the chosen language; it applies after the next restart."""
        self._persist_settings()
        ErrorDialog.show_info(
            tr("menu.file.language.restart_title"),
            tr("menu.file.language.restart_message"),
            parent=self.root,
        )

    def _on_close(self) -> None:
        """Flush settings, stop workers and close the window."""
        self._closing = True
        self._persist_settings()
        self._close_login_handle()
        if self._poll_after_id is not None:
            self.root.after_cancel(self._poll_after_id)
            self._poll_after_id = None
        if self._check_after_id is not None:
            self.root.after_cancel(self._check_after_id)
            self._check_after_id = None
        self.root.destroy()

    # --- Help ---

    def show_about(self) -> None:
        """Show the About dialog."""
        AboutDialog(self.root)

    def _maybe_check_updates(self) -> None:
        """Run the automatic check at startup when it is enabled."""
        if not self.check_updates_var.get():
            return
        self._start_update_check(manual=False)

    def check_updates_now(self) -> None:
        """Run an update check requested from the menu."""
        self._start_update_check(manual=True)

    def _start_update_check(self, manual: bool) -> None:
        """Start a background check; manual checks ignore the setting."""
        if self._closing or self._update_check_running:
            return
        if not manual and not self.check_updates_var.get():
            return
        self._update_check_running = True
        if manual:
            self.status_var.set(tr("status.checking_updates"))
        threading.Thread(
            target=self._update_worker, args=(manual,), daemon=True
        ).start()

    def _update_worker(self, manual: bool) -> None:
        """Query GitHub off the UI thread and report through the queue."""
        try:
            info = self._update_check_fn()
        except Exception as exc:
            logger.info("Update check failed: %s", exc)
            self._events.put(("update", manual, None, str(exc)))
            return
        self._events.put(("update", manual, info, None))

    def _on_update_result(self, manual: bool, info, error) -> None:
        """Show the result on the UI thread; automatic checks stay quiet."""
        self._update_check_running = False
        checking_text = tr("status.checking_updates")
        if manual and self.status_var.get() == checking_text:
            self.status_var.set(tr("status.ready"))

        if error:
            if manual:
                ErrorDialog.show_warning(
                    tr("dialog.update_failed.title"),
                    tr("dialog.update_failed.message", error=error),
                    parent=self.root,
                )
            return

        if info is not None:
            UpdateDialog(self.root, info)
        elif manual:
            ErrorDialog.show_info(
                tr("dialog.update_latest.title"),
                tr("dialog.update_latest.message", version=__version__),
                parent=self.root,
            )
