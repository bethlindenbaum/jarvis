"""Compare inventory with system utilities locally. Report no names or identifiers."""
import argparse
import json
from pathlib import Path
import subprocess

from wayne.desktop.inventory import capture


def check():
    first = capture()
    info = json.loads(subprocess.check_output(
        ["/usr/sbin/system_profiler", "SPDisplaysDataType", "-json"], timeout=30))
    screens = [s for gpu in info["SPDisplaysDataType"] for s in gpu.get("spdisplays_ndrvs", [])]
    print("Screen counts (Wayne, system_profiler)", len(first.screens), len(screens))
    for s in screens:
        print("Display mode", s.get("_spdisplays_resolution"), s.get("spdisplays_resolution"))
    front = subprocess.check_output(["/usr/bin/lsappinfo", "front"], timeout=10).decode().strip()
    details = subprocess.check_output(["/usr/bin/lsappinfo", "info", "-only", "name", front],
                                      timeout=10).decode()
    print("Frontmost name matches lsappinfo", bool(first.active and first.active in details))
    print("Frontmost among running apps", first.active in first.running)
    direct = {a.stem for folder in ("/Applications", "/System/Applications")
              for a in Path(folder).glob("*.app") if a.is_dir()}
    print("Standard top-level bundles found", len(direct.intersection(first.installed)), "of", len(direct))
    for missing in direct.difference(first.installed):
        print("Missing entry diagnostics: linked, unusual text, normalized equivalent",
              any((Path(folder)/(missing + ".app")).is_symlink() for folder in ("/Applications", "/System/Applications")),
              not missing.isprintable(), any(missing.strip().casefold() == n.strip().casefold() for n in first.installed))
    second = capture()
    print("Repeated screen geometry matches", first.screens == second.screens)
    print("Repeated app catalog matches", first.installed == second.installed)
    print("Snapshot counts", len(second.running), len(second.installed))
    print("Screen geometry", [(s.width, s.height, s.pixels, s.primary, s.builtin) for s in second.screens])


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--run", required=True, action="store_true")
    parser.parse_args()
    check()
