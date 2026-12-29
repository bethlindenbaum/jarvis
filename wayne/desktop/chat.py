"""Terminal-only bridge. Chat providers never receive a desktop execution handle."""
import re
import sys

from . import focus, launcher

HELP = ("Use /desktop on for direct Mac commands, /desktop off to stop, or "
        "/desktop <request> for one local command. Try /desktop windows Safari.")
COMMANDS = {"/windows", "/focus", "/back", "/minimize", "/restore", "/maximize",
            "/place", "/undo", "/open", "/launch"}
PLACEMENT_INTENT = re.compile(
    r"^(?:slide|move|shift|place|put|bring|send|tile|center|give|make|have)\b.*"
    r"\b(?:onto|to|across|over|half|side|fill|entire|other|external|current|secondary|built-in)\b.*"
    r"\b(?:display|screen|monitor|laptop|macbook)\b", re.I)
POLITE = re.compile(r"^(?:wayne,? +)?(?:(?:can|could|would) you +)?(?:please +)?", re.I)


class DesktopChat:
    def __init__(self):
        self.enabled = False
        self.switcher = focus.Focus()
        self.launcher = launcher.Launcher()

    def close(self):
        self.enabled = False
        self.switcher.close()

    def handle(self, text):
        parts = text.split(maxsplit=1)
        if not parts:
            return False
        verb = parts[0].casefold()
        explicit = verb == "/desktop"
        request = parts[1] if explicit and len(parts) == 2 else text
        option = request.casefold()
        if explicit:
            if len(parts) == 1 or option in ("help", "status"):
                print("Direct Mac commands", "on." if self.enabled else "off.", HELP)
                return True
            if option == "off":
                self.close()
                print("Direct Mac commands off. Window numbers and undo history cleared.")
                return True
        elif not self.enabled:
            if verb in COMMANDS:
                print(HELP)
                return True
            return False
        elif text.startswith("/") and verb not in COMMANDS:
            return False

        # Keep conversational 'back', 'undo' and Windows questions in chat.
        direct = POLITE.sub("", request).rstrip("?!.")
        suggest = explicit or bool(PLACEMENT_INTENT.search(direct))
        if not explicit and verb not in COMMANDS:
            if re.match(r"^(?:windows\b|back$|undo\b|focus on\b)", direct, re.I):
                return False
            if not (suggest or focus.request(request) or focus.request(direct) or launcher.window_request(direct)[0]):
                return False
        if not sys.stdin.isatty():
            print("Real Mac controls require an interactive terminal. Nothing sent.")
            return True
        if explicit and option == "on":
            self.enabled = True
            print("Direct Mac commands on for this chat. Running apps can focus or open new windows "
                  "immediately. Other changes require approval. Placement suggestions use local Ollama. Use /desktop off to stop.")
            return True
        if not request.isprintable():
            print("Use a single line. No desktop action requested.")
            return True
        if not request.startswith("/") and (launcher.window_request(direct)[0] or focus.request(direct)):
            request = direct
        try:
            if not launcher.dispatch(request, self.switcher, self.launcher, suggest=suggest):
                print("No matching desktop command. Nothing sent to chat.", focus.HELP)
        except KeyboardInterrupt:
            self.close()
            print("Desktop controls stopped. Check the window before retrying.")
        return True
