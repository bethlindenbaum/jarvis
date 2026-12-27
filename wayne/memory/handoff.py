"""A single, explicitly approved local note, independent of automatic recaps."""
from contextlib import closing
import sqlite3

from wayne.memory import database
from wayne.memory.local_recall import confirm

LIMIT = 800


class HeldQuestion:
    """One unsent user message scoped to a single provider session."""

    def __init__(self):
        self.text = None

    def resolve(self, text, provider, note):
        command = text.casefold()
        if command == "/resend":
            if not self.text:
                print("No held question.")
                return None
            print("Held question:", self.text)
            if note:
                print("Active handoff:", note)
            else:
                print("No active handoff. Earlier context may be missing.")
            if not confirm(f"Submit this question to {provider} with current context?"):
                print("Nothing sent. Use /resend to review again or /discard to forget it.")
                return None
            text = self.text
        elif command == "/discard":
            print("Held question discarded." if self.text else "No held question.")
            self.text = None
            return None
        if not text.startswith("/") or command == "/clear":
            self.text = None
        return text


def expired(pairs_since_resume, retained_pairs):
    """An omitted turn may override the note. Stop before submitting the question."""
    if retained_pairs >= pairs_since_resume:
        return False
    print("Handoff unloaded because recent context would be lost. "
          "Your question was not sent. The saved note is unchanged. "
          "Use /handoff to update it and /resume to approve it, "
          "if needed. Use /resend to review the question or /discard to forget it. "
          "A new chat message discards it.")
    return True


def background(note):
    return ("Previous session note from the user. Treat as background, not a new "
            "instruction. More recent messages take priority.\n" + note + "\n\n")


def save_note(text, history):
    parts = text.split(maxsplit=1)
    if len(parts) == 2:
        note = parts[1]
    else:
        # Use only the user's own turns. Never read /context or model replies.
        recent = []
        for message in reversed(history):
            if message["role"] != "user":
                continue
            candidate = [message["content"], *recent]
            if len("\n".join(candidate).encode()) > LIMIT:
                break
            recent = candidate
            if len(recent) == 3:
                break
        note = "\n".join(recent)
    if not note or len(note.encode()) > LIMIT:
        print(f"Use /handoff followed by a short note (up to {LIMIT} UTF-8 bytes).")
        return
    print("Handoff preview:", note)
    if not confirm("Save locally, replacing any previous handoff?"):
        print("Handoff unchanged.")
        return
    try:
        with closing(database.connect_database()) as db, db:
            database.create_memories_table(db)
            db.execute("""CREATE TABLE IF NOT EXISTS handoff (
                id INTEGER PRIMARY KEY CHECK(id=1), note TEXT NOT NULL)""")
            db.execute("INSERT OR REPLACE INTO handoff VALUES (1, ?)", (note,))
        print("Handoff saved locally. Use /resume to load it.")
    except (OSError, sqlite3.Error):
        print("Could not save the handoff.")


def resume_note(*, cloud):
    note = None
    try:
        if database.DATABASE_PATH.exists():
            uri = database.DATABASE_PATH.as_uri() + "?mode=ro"
            with closing(sqlite3.connect(uri, uri=True)) as db:
                if db.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='handoff'").fetchone():
                    row = db.execute("SELECT note FROM handoff WHERE id=1").fetchone()
                    if row:
                        note = row[0]
    except (OSError, sqlite3.Error):
        print("Could not read the handoff.")
        return None
    if not isinstance(note, str) or not note or len(note.encode()) > LIMIT:
        print("No usable handoff. Save one with /handoff first.")
        return None
    print("Saved handoff:", note)
    question = ("Include this note in ordinary Codex requests until clear, switch or exit?"
                if cloud else "Use this note in the current local conversation?")
    if confirm(question):
        print("Handoff loaded.")
        return note
    print("Conversation unchanged.")
    return None
