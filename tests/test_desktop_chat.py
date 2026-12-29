from contextlib import redirect_stdout
from io import StringIO
from unittest import IsolatedAsyncioTestCase, TestCase
from unittest.mock import AsyncMock, Mock, call, patch

from wayne.desktop.chat import DesktopChat
from wayne.desktop import focus, launcher
from wayne.native import terminal as native
from wayne.providers import codex_chat
from wayne.routing import trial


class ChatTests(TestCase):
    def setUp(self):
        self.chat = DesktopChat()
        self.enterContext(patch("sys.stdin.isatty", return_value=True))
        self.enterContext(redirect_stdout(StringIO()))

    def test_session_opt_in(self):
        with patch.object(launcher, "helper", return_value="running") as inspect, \
                patch.object(launcher, "existing") as existing:
            self.assertFalse(self.chat.handle("Open Safari"))
            self.chat.handle("/desktop on")
            self.assertTrue(self.chat.handle("Wayne, could you open another Safari window?"))
            existing.assert_called_once_with(self.chat.switcher, "Safari", True)
            inspect.assert_called_once_with("inspect", "Safari")
            self.chat.handle("/desktop off")
            self.assertFalse(self.chat.handle("Open Safari"))

    def test_ordinary_conversation(self):
        self.chat.handle("/desktop on")
        with patch.object(launcher, "dispatch") as run:
            for text in ("Explain transistors", "How do I open Safari?", "Focus on my homework",
                         "Give me an overview of my laptop", "Windows vs macOS", "undo", "back", "yes", "/clear", "/memories",
                         "/review falcon", "/mode off", "What is an external monitor?"):
                self.assertFalse(self.chat.handle(text), text)
            run.assert_not_called()

    def test_single_command_keeps_history(self):
        with patch.object(self.chat.switcher, "handle") as run:
            self.chat.handle("/desktop minimize #4")
            self.chat.handle("/desktop /undo")
            self.assertFalse(self.chat.enabled)
            self.assertEqual(run.call_args_list, [call(dict(command="minimize", id=4)),
                                                 call(dict(command="undo"))])

    def test_pipe_and_invalid(self):
        with patch.object(launcher, "dispatch") as run, patch("sys.stdin.isatty", return_value=False):
            for text in ("/desktop on", "/desktop open Safari", "/desktop /windows"):
                self.assertTrue(self.chat.handle(text))
            self.assertFalse(self.chat.enabled)
            run.assert_not_called()

    def test_no_fallthrough(self):
        with patch.object(launcher.interpret, "suggest", return_value=None):
            self.assertTrue(self.chat.handle("/desktop nonsense"))
            self.assertTrue(self.chat.handle("/windows"))
            self.chat.handle("/desktop on")
            self.assertTrue(self.chat.handle("/place #0"))
            self.assertTrue(self.chat.handle("Slide Safari onto the other monitor"))

    def test_cancel(self):
        self.chat.handle("/desktop on")
        with patch.object(self.chat.switcher, "call", side_effect=[
                dict(status="statePreview", action="minimize", name="Safari", geometry="frame"),
                dict(status="cancelled")]) as rpc, patch("builtins.input", return_value=""):
            self.chat.handle("minimize #4")
            self.assertFalse(self.chat.handle("yes"))
            self.assertEqual(rpc.call_args_list, [call(dict(command="minimize", id=4)),
                                                 call(dict(command="cancel"))])


class SessionTests(IsolatedAsyncioTestCase):
    async def test_native_round_trip(self):
        session = Mock()
        session.chat = object()
        inputs = ["new", "y", "/desktop on", "Explain gates", "/windows Safari",
                  "Minimize #2", "n", "Go deeper", "exit"]
        with patch("sys.stdin.isatty", return_value=True), patch("builtins.input", side_effect=inputs), \
                patch.object(native, "respond", new_callable=AsyncMock, return_value="Open Safari") as send, \
                patch.object(launcher, "helper") as launch, patch.object(focus.Focus, "call", side_effect=[
                    dict(status="listed", windows=[]),
                    dict(status="statePreview", name="Safari", action="minimize", geometry="A"),
                    dict(status="cancelled")]) as rpc, redirect_stdout(StringIO()):
            await native.terminal(session)
        self.assertEqual(send.await_args_list, [call(session, "Explain gates"), call(session, "Go deeper")])
        launch.assert_not_called()
        self.assertEqual(rpc.call_args_list[-1], call(dict(command="cancel")))

    async def test_routed_profiles(self):
        for profile in ("efficiency", "intelligence", "private"):
            with patch("sys.stdin.isatty", return_value=True), redirect_stdout(StringIO()), \
                    patch("builtins.input", side_effect=["/desktop on", "Restore #2", "exit"]), \
                    patch.object(focus.Focus, "handle") as run, patch.object(focus.Focus, "close") as close:
                await trial.dialogue(Mock(), profile)
                run.assert_called_once_with(dict(command="restore", id=2))
                close.assert_called_once()

    async def test_codex_terminal(self):
        with patch("sys.stdin.isatty", return_value=True), redirect_stdout(StringIO()), \
                patch("builtins.input", side_effect=["/desktop windows Safari", EOFError]), \
                patch.object(focus.Focus, "handle") as run:
            await codex_chat.dialogue_loop(Mock())
            run.assert_called_once_with(dict(command="list", name="Safari"))
