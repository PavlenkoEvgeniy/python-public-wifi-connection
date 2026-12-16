"""Tests for window positioning helpers."""

from public_wifi_portal import positioning
from public_wifi_portal.positioning import (
    center_on_screen,
    center_over_parent,
    centered_origin,
    choose_monitor,
)


class FakeWindow:
    """Tk window stand-in for positioning tests."""

    def __init__(
        self,
        *,
        screen=(1920, 1080),
        pointer=(100, 100),
        mapped=True,
        offset=(0, 0),
        req_size=(300, 200),
        parent_size=(800, 600),
        parent_root=(50, 40),
    ):
        self.screen = screen
        self.pointer = pointer
        self.mapped = mapped
        self.offset = offset
        self.req_size = req_size
        self.parent_size = parent_size
        self.parent_root = parent_root
        self.geometry_calls = []
        self.x = 0
        self.y = 0
        self.width = 0
        self.height = 0
        self.updates = 0
        self.calls = []

    def geometry(self, spec):
        self.geometry_calls.append(spec)
        self.calls.append(("geometry", spec))
        size, x, y = spec.split("+")
        width, height = size.split("x")
        self.width = int(width)
        self.height = int(height)
        self.x = int(x)
        self.y = int(y)

    def update(self):
        self.updates += 1
        self.calls.append(("update",))

    def update_idletasks(self):
        pass

    def winfo_pointerx(self):
        return self.pointer[0]

    def winfo_pointery(self):
        return self.pointer[1]

    def winfo_screenwidth(self):
        return self.screen[0]

    def winfo_screenheight(self):
        return self.screen[1]

    def winfo_ismapped(self):
        return self.mapped

    def winfo_rootx(self):
        return self.x + self.offset[0]

    def winfo_rooty(self):
        return self.y + self.offset[1]

    def winfo_reqwidth(self):
        return self.req_size[0]

    def winfo_reqheight(self):
        return self.req_size[1]

    def winfo_width(self):
        return self.parent_size[0]

    def winfo_height(self):
        return self.parent_size[1]


class TestCenteredOrigin:
    def test_centers_inside_container(self):
        assert centered_origin((1920, 1080), (760, 620)) == (580, 230)

    def test_larger_window_gets_negative_origin(self):
        assert centered_origin((100, 100), (200, 50)) == (-50, 25)


class TestChooseMonitor:
    def test_picks_matching_monitor(self):
        monitors = [(0, 0, 1920, 1080), (1920, 0, 1280, 1024)]
        assert choose_monitor(monitors, (2000, 100)) == (1920, 0, 1280, 1024)

    def test_no_monitor_contains_point(self):
        assert choose_monitor([(0, 0, 100, 100)], (-5, 0)) is None


class TestCenterOnScreen:
    def test_centers_on_containing_monitor(self):
        window = FakeWindow(pointer=(2000, 100))
        monitors = [(0, 0, 1920, 1080), (1920, 0, 1280, 1024)]
        center_on_screen(window, 760, 620, monitors=monitors)
        assert window.geometry_calls == ["760x620+2180+202"]

    def test_clamps_oversized_window_to_monitor(self):
        window = FakeWindow(pointer=(10, 10))
        center_on_screen(window, 5000, 4000, monitors=[(0, 0, 1920, 1080)])
        assert window.geometry_calls[0] == "5000x4000+0+0"

    def test_falls_back_to_virtual_screen(self):
        window = FakeWindow(pointer=(10, 10))
        center_on_screen(window, 760, 620, monitors=[])
        assert window.geometry_calls[0] == "760x620+580+230"

    def test_virtual_screen_origin_never_negative(self):
        window = FakeWindow(screen=(400, 300), pointer=(10, 10))
        center_on_screen(window, 760, 620, monitors=[])
        assert window.geometry_calls[0] == "760x620+0+0"

    def test_detects_monitors_when_none_passed(self, monkeypatch):
        window = FakeWindow(pointer=(10, 10))
        monkeypatch.setattr(positioning, "choose_monitor", lambda monitors, pointer: None)
        center_on_screen(window, 760, 620)
        assert window.geometry_calls[0] == "760x620+580+230"

    def test_unmapped_window_skips_alignment(self):
        window = FakeWindow(mapped=False)
        center_on_screen(window, 760, 620, monitors=[])
        assert len(window.geometry_calls) == 1


class TestCenterOverParent:
    def test_centers_over_parent(self):
        window = FakeWindow(req_size=(300, 200))
        parent = FakeWindow(parent_size=(800, 600), offset=(50, 40))
        center_over_parent(window=window, parent=parent)
        assert window.geometry_calls == ["300x200+300+240"]

    def test_explicit_dimensions(self):
        window = FakeWindow()
        parent = FakeWindow(parent_size=(800, 600), offset=(0, 0))
        center_over_parent(window=window, parent=parent, width=400, height=100)
        assert window.geometry_calls == ["400x100+200+250"]


class TestAlignClient:
    def test_corrects_frame_offset(self):
        window = FakeWindow(offset=(5, 7))
        center_on_screen(window, 760, 620, monitors=[])
        # First placement plus corrected placement accounting for the frame.
        assert window.geometry_calls == [
            "760x620+580+230",
            "760x620+575+223",
        ]

    def test_already_aligned_stops_after_one_placement(self):
        window = FakeWindow(offset=(0, 0))
        center_on_screen(window, 760, 620, monitors=[])
        assert len(window.geometry_calls) == 1
