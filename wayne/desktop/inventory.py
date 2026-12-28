"""Read-only Mac inventory. No model, database, title collection or actions."""
from dataclasses import dataclass
import json
from pathlib import Path
import subprocess
import sys

HELP = "Use /show, /displays, /active, /running, /windows [app], /apps [filter], /access, /refresh or exit."


class InventoryError(Exception):
    pass


def clean(name):
    if not isinstance(name, str) or not name.strip():
        raise ValueError
    return "".join(c if c.isprintable() else " " for c in name)


def flag(value):
    if type(value) is not bool:
        raise ValueError
    return value


def number(value, positive=False):
    if type(value) is not int or (positive and value <= 0):
        raise ValueError
    return value


@dataclass(frozen=True)
class Screen:
    name: str
    builtin: bool
    primary: bool
    x: int
    y: int
    width: int
    height: int
    pixels: tuple | None

    @classmethod
    def parse(cls, row):
        px = row["pixels"]
        if px is not None:
            if not isinstance(px, list) or len(px) != 2:
                raise ValueError
            px = tuple(number(n, True) for n in px)
        return cls(clean(row["name"]), flag(row["builtin"]), flag(row["primary"]),
                   number(row["x"]), number(row["y"]), number(row["width"], True),
                   number(row["height"], True), px)

    def relative(self, main):
        if self.primary:
            return "primary"
        if main is None:
            return "position unknown"
        parts = []
        if self.x + self.width <= main.x:
            parts.append("left of")
        elif self.x >= main.x + main.width:
            parts.append("right of")
        if self.y + self.height <= main.y:
            parts.append("above")
        elif self.y >= main.y + main.height:
            parts.append("below")
        return " / ".join(parts) + " primary" if parts else "overlaps primary"


@dataclass(frozen=True)
class Inventory:
    active: str | None
    running: tuple
    installed: tuple
    screens: tuple
    partial: bool
    accessibility: bool

    @classmethod
    def parse(cls, data):
        def names(key):
            if not isinstance(data[key], list):
                raise ValueError
            return tuple(sorted(map(clean, data[key]), key=str.casefold))
        if not isinstance(data["screens"], list):
            raise ValueError
        screens = tuple(sorted(map(Screen.parse, data["screens"]), key=lambda d: (d.x, d.y)))
        return cls(clean(data["active"]) if data["active"] is not None else None,
                   names("running"), names("installed"), screens,
                   flag(data["partial"]), flag(data["accessibility"]))


def capture():
    return query(Inventory.parse)


def query(parse, *options):
    if sys.platform != "darwin":
        raise InventoryError("Read-only discovery currently requires macOS.")
    try:
        result = subprocess.run(["/usr/bin/swift", str(Path(__file__).with_suffix(".swift").resolve()), *options],
                                capture_output=True, check=True, timeout=45, stdin=subprocess.DEVNULL)
        return parse(json.loads(result.stdout))
    except subprocess.TimeoutExpired:
        raise InventoryError("Inventory timed out. Use /refresh to retry.") from None
    except (OSError, subprocess.CalledProcessError):
        raise InventoryError("Could not run the Mac inventory. Check Swift developer tools.") from None
    except (KeyError, TypeError, ValueError):
        raise InventoryError("Invalid inventory response. No results displayed.") from None


def displays(snapshot):
    if not snapshot.screens:
        print("No display information available in this session.")
        return
    main = next((s for s in snapshot.screens if s.primary), None)
    for i, screen in enumerate(snapshot.screens, 1):
        kind = "built-in" if screen.builtin else "external or virtual"
        label = screen.relative(main)
        print(f"{i}. {screen.name} ({kind}, {label})")
        px = " × ".join(map(str, screen.pixels)) if screen.pixels else "unknown"
        print(f"   {screen.width} × {screen.height} points at ({screen.x}, {screen.y})"
              f" · mode pixels {px}")


def show(snapshot, command):
    parts = command.split(maxsplit=1)
    if command == "/show":
        print(f"{len(snapshot.running)} running apps · {len(snapshot.installed)} installed names"
              f" · {len(snapshot.screens)} active screens")
    if command in ("/show", "/displays"):
        displays(snapshot)
    if command in ("/show", "/active"):
        print("Frontmost at capture:", snapshot.active or "unavailable")
    elif parts[:1] == ["/apps"]:
        query = parts[1].casefold() if len(parts) == 2 else ""
        matches = [name for name in snapshot.installed if query in name.casefold()]
        print("\n".join(matches) or "No matching installed names in scanned folders.")
    elif command == "/running":
        print("\n".join(snapshot.running) or "No regular running apps reported.")
    elif command == "/access":
        print("Accessibility trusted for this helper:", "yes" if snapshot.accessibility else "no")
    elif command != "/displays":
        print(HELP)
    if snapshot.partial and (command == "/show" or parts[:1] == ["/apps"]):
        print("Some application folders could not be scanned.")


def run():
    print("Read-only Mac snapshot. Local only. No window titles or screen capture.")
    print(HELP)
    snapshot = None
    command = "/refresh"
    while True:
        try:
            if command == "/refresh":
                snapshot = None
                snapshot = capture()
                show(snapshot, "/show")
            elif command in ("exit", "/exit"):
                return
            elif command.split(maxsplit=1)[:1] == ["/windows"]:
                from . import windows
                parts = command.split(maxsplit=1)
                windows.show(windows.capture(), parts[1] if len(parts) == 2 else "")
            elif snapshot is None:
                print("No current snapshot. Use /refresh or exit.")
            else:
                show(snapshot, command)
        except InventoryError as error:
            print(error)
        except KeyboardInterrupt:
            return
        try:
            command = input("Mac inventory > ").strip()
        except (EOFError, KeyboardInterrupt):
            return
