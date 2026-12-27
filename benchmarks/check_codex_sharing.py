"""Opt-in end-to-end check of Wayne's terminal using synthetic memory only."""
import argparse
from contextlib import closing
import json
from pathlib import Path
import runpy
from tempfile import TemporaryDirectory
from time import monotonic
from unittest.mock import patch

from wayne.memory import database
from wayne.providers.codex_adapter import Server
from personality import USER_NAME, ASSISTANT_NAME


def check():
    original = Server.call
    answers = []
    questions = [
        "My test chip is Larch-61. Reply with only my name then your name.",
        "Return only the exact stored project title.",
        "What is my test chip called? Reply with the name only.",
    ]

    async def inspect(server, method, **params):
        if method != "thread/sample":
            return await original(server, method, **params)
        index = len(answers)
        prompt = params["prompt"]
        dialogue = json.loads(prompt.split("\n", 1)[1])
        if index >= 3 or questions[index] not in dialogue[-1]["content"]:
            raise RuntimeError("Unexpected sample request")
        if "violet-927" in prompt or "denied-request" in prompt:
            raise RuntimeError("Blocked unrelated or denied memory")
        if index == 1:
            if len(dialogue) != 1 or "Quartz-73" not in prompt or "Larch-61" in prompt:
                raise RuntimeError("Shared request was not isolated")
        elif "Quartz-73" in prompt or questions[1] in prompt or len(dialogue) != index + 1:
            raise RuntimeError("Ordinary history included unexpected context")
        start = monotonic()
        result = await original(server, method, **params)
        print(f"Sample {index + 1}: {monotonic() - start:.2f}s")
        answers.append(result.get("text") or "")
        return result

    lines = ["/provider codex", "yes", questions[0], "/memories",
             "What is my favorite color?", "/share 1 denied-request", "no",
             "/share 2 " + questions[1], "yes", questions[2], "/provider ollama",
             "exit"]
    with TemporaryDirectory() as folder, patch.object(
            database, "DATABASE_PATH", Path(folder) / "synthetic.db"):
        with closing(database.connect_database()) as db:
            database.create_memories_table(db)
            database.save_memory(db, "preference", "favorite_color", "violet-927")
            database.save_memory(db, "project", "current_project", "Quartz-73")
        with patch.object(Server, "call", inspect), patch("builtins.input", side_effect=lines):
            state = runpy.run_path(str(Path(__file__).resolve().parents[1] / "main.py"))
        if len(answers) != 3 or len(state["messages"]) != 1:
            raise RuntimeError("Incomplete test or unexpected local history")
        names = answers[0].casefold()
        if (not 0 <= names.find(USER_NAME.casefold()) < names.find(ASSISTANT_NAME.casefold())
                or "Quartz-73" not in answers[1] or "Larch-61" not in answers[2]
                or "Quartz-73" in answers[2]):
            raise RuntimeError("Review identity, share or recall response")
        print("Identity, one-time sharing, continuity and switch checks passed.")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--run", action="store_true", required=True,
                        help="Use three samples from your signed-in Codex allowance")
    parser.parse_args()
    check()
