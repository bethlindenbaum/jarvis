import os
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import patch

from wayne.actions.permissions import Decision
from wayne.actions.workspace import BoundaryError, MAX_BYTES, Workspace, decode_text

YES = Decision.APPROVE_ONCE


class WorkspaceTests(TestCase):
    def setUp(self):
        parent = Path(self.enterContext(TemporaryDirectory())).resolve()
        self.root = parent / "Test Project"
        self.source = self.root / "src" / "test file.py"
        self.source.parent.mkdir(parents=True)
        self.source.write_text("sample")
        self.name = "src/test file.py"
        self.outside = parent / "outside.py"
        self.outside.write_text("outside")
        self.workspace = Workspace(self.root)

    def test_metadata_only_and_single_use(self):
        with patch("os.open", wraps=os.open) as opened, patch("builtins.open") as ordinary:
            preview = self.workspace.preview(self.name)
            self.assertEqual((preview.root, preview.relative, preview.size),
                             (self.root, self.name, 6))
            self.assertTrue(self.workspace.confirm_local(preview, decision=YES))
            self.assertFalse(self.workspace.confirm_local(preview, decision=YES))
            ordinary.assert_not_called()
            for call in opened.call_args_list:
                self.assertTrue(call.args[1] & os.O_DIRECTORY)
                self.assertTrue(call.args[1] & os.O_NOFOLLOW)

    def test_no_implicit_or_cross_session_approval(self):
        for decision in (None, False, True, "yes", "share", Decision.DENY):
            preview = self.workspace.preview(self.name)
            self.assertFalse(self.workspace.confirm_local(preview, decision=decision))
            self.assertFalse(self.workspace.confirm_local(preview, decision=YES))
        preview = self.workspace.preview(self.name)
        other = Workspace(self.root)
        other.preview(self.name)
        self.assertFalse(other.confirm_local(preview, decision=YES))
        self.workspace.preview(self.name)
        self.assertFalse(self.workspace.confirm_local(preview, decision=YES))

    def test_invalid_paths_and_existing_sensitive_files(self):
        for name in (".env", ".git/config.txt", "credentials.json", "Secrets.py",
                     "private_key.txt", "tokens.md", "file.bin"):
            path = self.root / name
            path.parent.mkdir(exist_ok=True)
            path.write_text("fixture")
            with self.assertRaises(BoundaryError):
                self.workspace.preview(name)
        for name in ("", None, self.name + "\x00", str(self.outside), "../outside.py",
                     "src/../src/test file.py", "src//test file.py", "missing.md", "src"):
            with self.subTest(name=name), self.assertRaises(BoundaryError):
                self.workspace.preview(name)

    def test_directory_and_file_links_and_special_files(self):
        (self.root / "linked.py").symlink_to(self.outside)
        (self.root / "folder").symlink_to(self.source.parent)
        os.link(self.outside, self.root / "hard.py")
        os.mkfifo(self.root / "pipe.py")
        (self.root / "dir.py").mkdir()
        for name in ("linked.py", "folder/test file.py", "hard.py", "pipe.py", "dir.py"):
            with self.subTest(name=name), self.assertRaises(BoundaryError):
                self.workspace.preview(name)

    def test_untrusted_roots(self):
        alias = self.root.parent / "alias"
        alias.symlink_to(self.root)
        for root in (Path("/"), Path("."), alias, alias / "src", self.source, self.root / ".."):
            with self.subTest(root=root), self.assertRaises(BoundaryError):
                Workspace(root)

    def test_size_limit(self):
        self.source.write_bytes(b"x" * MAX_BYTES)
        self.assertEqual(self.workspace.preview(self.name).size, MAX_BYTES)
        self.source.write_bytes(b"x" * (MAX_BYTES + 1))
        with self.assertRaises(BoundaryError):
            self.workspace.preview(self.name)

    def test_change_replacement_and_link_swap(self):
        preview = self.workspace.preview(self.name)
        self.source.write_text("changed")
        self.assertFalse(self.workspace.confirm_local(preview, decision=YES))
        preview = self.workspace.preview(self.name)
        self.source.rename(self.root / "original.py")
        self.source.write_text("changed")
        self.assertFalse(self.workspace.confirm_local(preview, decision=YES))
        preview = self.workspace.preview(self.name)
        self.source.unlink()
        self.source.symlink_to(self.outside)
        self.assertFalse(self.workspace.confirm_local(preview, decision=YES))

    def test_workspace_replacement(self):
        preview = self.workspace.preview(self.name)
        self.root.rename(self.root.parent / "original")
        self.source.parent.mkdir(parents=True)
        self.source.write_text("sample")
        self.assertFalse(self.workspace.confirm_local(preview, decision=YES))
        with self.assertRaises(BoundaryError):
            self.workspace.preview(self.name)

    def test_synthetic_content_filter(self):
        self.assertEqual(decode_text("β = 2\n".encode()), "β = 2\n")
        for data in (b"\xff", b"ab\0cd", b"\x1b[2J", b"x" * (MAX_BYTES + 1)):
            with self.assertRaises(BoundaryError):
                decode_text(data)

    def test_invalid_replacement_cancels_previous_preview(self):
        previous = self.workspace.preview(self.name)
        with self.assertRaises(BoundaryError):
            self.workspace.preview("../outside.py")
        self.assertFalse(self.workspace.confirm_local(previous, decision=YES))

    def test_real_text_and_boundary_sizes(self):
        for text in ("", "β = 2\n", "a" * MAX_BYTES):
            self.source.write_bytes(text.encode())
            preview = self.workspace.preview(self.name)
            self.assertEqual(self.workspace.read_local(preview, decision=YES), text)
            with self.assertRaises(BoundaryError):
                self.workspace.read_local(preview, decision=YES)

    def test_denial_or_metadata_check_never_grants_a_read(self):
        with patch("os.read") as read:
            for decision in (Decision.DENY, True, "yes"):
                preview = self.workspace.preview(self.name)
                with self.assertRaises(BoundaryError):
                    self.workspace.read_local(preview, decision=decision)
                with self.assertRaises(BoundaryError):
                    self.workspace.read_local(preview, decision=YES)
            preview = self.workspace.preview(self.name)
            self.assertTrue(self.workspace.confirm_local(preview, decision=YES))
            with self.assertRaises(BoundaryError):
                self.workspace.read_local(preview, decision=YES)
            read.assert_not_called()

    def test_swap_between_stat_and_open_never_reads_replacement(self):
        original_open = os.open
        for link in (False, True):
            preview = self.workspace.preview(self.name)

            def swap(name, flags, **kwargs):
                if name == self.source.name:
                    self.source.unlink()
                    if link:
                        self.source.symlink_to(self.outside)
                    else:
                        self.source.write_text("replacement")
                return original_open(name, flags, **kwargs)

            with patch("os.open", side_effect=swap), patch("os.read") as read:
                with self.assertRaises(BoundaryError):
                    self.workspace.read_local(preview, decision=YES)
                read.assert_not_called()

    def test_mid_read_change_withholds_result_and_consumes_approval(self):
        real_read = os.read
        for change in ("grow", "replace", "move_parent"):
            self.source.parent.mkdir(exist_ok=True)
            self.source.write_text("sample")
            preview = self.workspace.preview(self.name)
            changed = False

            def mutate(fd, size):
                nonlocal changed
                block = real_read(fd, size)
                if not changed:
                    changed = True
                    if change == "grow":
                        with self.source.open("ab") as stream:
                            stream.write(b"x" * MAX_BYTES)
                    elif change == "replace":
                        self.source.rename(self.root / "old.py")
                        self.source.write_text("sample")
                    else:
                        self.source.parent.rename(self.root / "moved")
                return block

            with patch("os.read", side_effect=mutate):
                with self.assertRaises(BoundaryError):
                    self.workspace.read_local(preview, decision=YES)
            self.assertTrue(changed)
            with self.assertRaises(BoundaryError):
                self.workspace.read_local(preview, decision=YES)

    def test_short_reads_and_error_recovery(self):
        real_read = os.read
        preview = self.workspace.preview(self.name)
        with patch("os.read", side_effect=lambda fd, size: real_read(fd, min(size, 2))):
            self.assertEqual(self.workspace.read_local(preview, decision=YES), "sample")
        for result in (OSError("private details"), b""):
            preview = self.workspace.preview(self.name)
            with patch("os.read", side_effect=[result]), self.assertRaises(BoundaryError) as error:
                self.workspace.read_local(preview, decision=YES)
            self.assertNotIn("private details", str(error.exception))
        fresh = self.workspace.preview(self.name)
        self.assertEqual(self.workspace.read_local(fresh, decision=YES), "sample")

    def test_reject_binary_or_terminal_controls_in_real_files(self):
        for data in (b"\xff", b"sample\0binary", b"\x1b[2J"):
            self.source.write_bytes(data)
            with self.assertRaises(BoundaryError):
                self.workspace.read_local(self.workspace.preview(self.name), decision=YES)
