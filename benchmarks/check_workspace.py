"""Demonstrate one local read in a disposable directory, without either model."""
from pathlib import Path
from tempfile import TemporaryDirectory

from wayne.actions.fixtures import FILES
from wayne.actions.permissions import Decision
from wayne.actions.workspace import BoundaryError, Workspace


def main():
    with TemporaryDirectory(prefix="wayne-demo-") as folder:
        root = Path(folder).resolve()
        target = "Falcon/src/alu.py"
        path = root / target
        path.parent.mkdir(parents=True)
        path.write_text(FILES[target], encoding="utf-8")
        workspace = Workspace(root)
        preview = workspace.preview(target)
        print("Temporary project. Local read only. Nothing goes to a model.")
        print(f"Folder: {preview.root}\nFile: {preview.relative} ({preview.size} bytes)")
        try:
            answer = input("Read this file once? [y/N] ").strip().casefold()
        except (EOFError, KeyboardInterrupt):
            answer = ""
        if answer not in ("y", "yes"):
            print("Read cancelled.")
            return
        try:
            content = workspace.read_local(preview, decision=Decision.APPROVE_ONCE)
        except BoundaryError as error:
            print(f"Read stopped. {error}")
            return
        print("Verified local contents:")
        print(content)


if __name__ == "__main__":
    main()
