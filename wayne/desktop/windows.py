"""Read-only window observations. IDs are valid only for this observation."""
from dataclasses import dataclass
from .inventory import Screen, clean, flag, number, query


@dataclass(frozen=True)
class Window:
    id: int
    pid: int
    app: str
    x: int
    y: int
    width: int
    height: int
    onscreen: bool
    hidden: bool
    front_app: bool

    @classmethod
    def parse(cls, row):
        return cls(number(row["id"], True), number(row["pid"], True), clean(row["app"]),
                   number(row["x"]), number(row["y"]), number(row["width"], True),
                   number(row["height"], True), flag(row["onscreen"]), flag(row["hidden"]),
                   flag(row["frontApp"]))

    def overlap(self, screen):
        width = min(self.x + self.width, screen.x + screen.width) - max(self.x, screen.x)
        height = min(self.y + self.height, screen.y + screen.height) - max(self.y, screen.y)
        return max(width, 0) * max(height, 0)

    def displays(self, screens):
        areas = [(i, self.overlap(s)) for i, s in enumerate(screens, 1)]
        best = max((area for _, area in areas), default=0)
        if not best:
            return "outside known screens"
        labels = [str(i) for i, area in areas if area == best]
        if len(labels) > 1:
            return "tie across displays " + ", ".join(labels)
        others = [str(i) for i, area in areas if 0 < area < best]
        return "display " + labels[0] + (", also " + ", ".join(others) if others else "")


@dataclass(frozen=True)
class Snapshot:
    screens: tuple[Screen, ...]
    windows: tuple[Window, ...]

    @classmethod
    def parse(cls, data):
        if not isinstance(data["screens"], list) or not isinstance(data["windows"], list):
            raise ValueError
        screens = tuple(sorted(map(Screen.parse, data["screens"]), key=lambda s: (s.x, s.y)))
        windows = tuple(map(Window.parse, data["windows"]))
        if len({w.id for w in windows}) != len(windows):
            raise ValueError
        return cls(screens, windows)

    def matching(self, name):
        return tuple(w for w in self.windows if name.casefold() in w.app.casefold())


def capture():
    return query(Snapshot.parse, "--windows")


def show(snapshot, name=""):
    windows = snapshot.matching(name)
    if not windows:
        print("No matching window records. An app can still be running.")
        return
    from .inventory import displays
    displays(snapshot)
    print("Positions in points. Offscreen can mean minimized or on another desktop.")
    for w in windows:
        status = "app hidden" if w.hidden else "onscreen" if w.onscreen else "offscreen"
        front = ", frontmost app" if w.front_app else ""
        print(f"#{w.id} {w.app} ({status}{front}) · {w.displays(snapshot.screens)}"
              f" · ({w.x}, {w.y}) {w.width} × {w.height}")
