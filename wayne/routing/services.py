"""Session commands that never become ordinary conversation turns."""
import json

import config
from personality import ASSISTANT_NAME
from wayne.actions import planner, review
from wayne.actions.history import ActionHistory
from wayne.actions.terminal import handle_simulation
from wayne.memory import local_recall
from wayne.memory.memory import show_history, show_tokens
from wayne.providers import codex_chat


class Services:
    def __init__(self, actions=None):
        self.actions = actions if actions is not None else ActionHistory()
        self.choice = None

    async def handle(self, text, state, session, *, local_only):
        verb = text.split()[0].casefold()
        choice, self.choice = self.choice, None
        if choice and choice.handle(text):
            return True
        if verb == "/propose":
            self.choice = planner.local(text)
        elif verb == "/review":
            review.local(text)
        elif handle_simulation(text, self.actions):
            pass
        elif text.casefold() == "/history":
            show_history(state.transcript)
        elif text.casefold() == "/tokens":
            show_tokens(state.usage)
        elif verb == "/share":
            await self.share(text, session, local_only)
        elif not text.startswith("/") or verb in ("/memory", "/memories"):
            return local_recall.handle_local(text)
        else:
            return False
        return True

    @staticmethod
    async def share(text, session, local_only):
        if local_only or not session.connection:
            print("Sharing disabled or Codex paused. Nothing sent.")
            return
        await session.check()
        if not session.connection or session.blocked or session.allowed is not True:
            print("Could not verify included usage. Nothing sent.")
            return
        if session.remaining is not None and session.remaining <= 10:
            session.report()
            if not local_recall.confirm("Low allowance. Continue to the memory preview?"):
                return
        request = local_recall.approved_request(text, policy=config.ROUTING)
        if not request:
            return
        if len(json.dumps(request, ensure_ascii=False).encode()) > config.CODEX_DIALOGUE_BYTES:
            print("Share too long. Nothing sent.")
            return
        try:
            result = await codex_chat.interruptible(session.connection, request)
        except codex_chat.FAILURES as error:
            await session.pause(error)
            print("Share failed. A new preview and approval are required.")
        else:
            print(f"{ASSISTANT_NAME}: {result.text}")
