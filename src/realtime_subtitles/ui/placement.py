"""Where the subtitle window goes (DI1).

Its position and size are remembered per monitor setup: the set of screens
with their places, sizes and display scales. A setup seen before gets its
own remembered place back. A place on no connected screen -- a monitor was
unplugged, or the setup changed -- moves the window back onto the main
screen; so does "Reset position": bottom center, a margin above the
taskbar. Qt-free: screens arrive as plain values, in Qt's device-independent
pixels, so display scaling is already handled.
"""

from dataclasses import dataclass

Rect = tuple[int, int, int, int]  # x, y, width, height


@dataclass(frozen=True)
class Screen:
    """One screen's available area (the taskbar left out) and its display scale."""

    x: int
    y: int
    width: int
    height: int
    scale: float
    primary: bool


def setup_key(screens: list[Screen]) -> str:
    """A name for this monitor setup, the same whatever order the screens are listed in."""
    return "|".join(sorted(f"{s.width}x{s.height}@{s.x},{s.y}*{s.scale:g}" for s in screens))


def _main(screens: list[Screen]) -> Screen:
    return next((screen for screen in screens if screen.primary), screens[0])


def default_rect(screens: list[Screen], width: int, height: int, margin: int) -> Rect:
    """Bottom center of the main screen, narrowed to fit it."""
    main = _main(screens)
    width, height = min(width, main.width), min(height, main.height)
    return (main.x + (main.width - width) // 2, max(main.y, main.y + main.height - height - margin), width, height)


def _valid(saved) -> Rect | None:
    if not (isinstance(saved, (list, tuple)) and len(saved) == 4 and all(isinstance(v, int) for v in saved)):
        return None
    return tuple(saved) if saved[2] > 0 and saved[3] > 0 else None


def place(saved: dict, screens: list[Screen], width: int, height: int, margin: int) -> Rect:
    """The remembered place for this setup if it is on a connected screen; otherwise the default."""
    rect = _valid(saved.get(setup_key(screens)))
    if rect is not None:
        center_x, center_y = rect[0] + rect[2] // 2, rect[1] + rect[3] // 2
        if any(s.x <= center_x < s.x + s.width and s.y <= center_y < s.y + s.height for s in screens):
            return rect
    return default_rect(screens, width, height, margin)
