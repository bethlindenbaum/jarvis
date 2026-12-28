"""Local catalog and bounded previews. No model turns or saved transcripts."""
from dataclasses import dataclass
from datetime import datetime
import json
from pathlib import Path
from wayne.brain import ModelError
from wayne.providers.codex_chat import STARTER


def guard(ok):
    if not ok:
        raise ModelError("Native session check failed")


def safe(text):
    return "".join(c if c.isprintable() or c == "\n" else " " for c in text)


def protected(tid):
    return STARTER.exists() and tid == STARTER.read_text().strip()


async def catalog(server, cursor=None, selected=None):
    params = dict(currentAccountOnly=True, useStateDbOnly=True, limit=10, cursor=cursor)
    if selected:
        params["includedThreadIds"] = [selected]
    page = await server.call("thread/list", **params)
    rows = {}
    for row in page["data"]:
        tid = row["id"]
        guard(tid and not row.get("turns") and (not selected or tid == selected))
        if not protected(tid):
            date = datetime.fromtimestamp(row["updatedAt"]).strftime("%Y-%m-%d %H:%M")
            name = safe(row.get("name") or "(untitled)").replace("\n", " ")[:90]
            folder = safe(Path(row["cwd"]).name).replace("\n", " ")[:40]
            rows[tid] = f"{date}  {folder}  {name}"
    return rows, page.get("nextCursor")


async def metadata(server, tid):
    guard(tid and not protected(tid))
    rows, _ = await catalog(server, selected=tid)
    guard(tid in rows)
    row = (await server.call("thread/read", threadId=tid, includeTurns=False))["thread"]
    guard(row["id"] == tid and not row.get("turns"))
    return row


async def recent(server, tid, limit=3):
    page = await server.call("thread/turns/list", threadId=tid, limit=limit,
                             sortDirection="desc", itemsView="full")
    guard(len(page["data"]) <= limit)
    return page["data"]


@dataclass(frozen=True)
class Preview:
    tid: str
    head: str
    messages: tuple
    busy: bool
    interrupted_after: str = ""

    def payload(self):
        return json.dumps(self.messages, ensure_ascii=False)


async def preview(server, tid):
    row = await metadata(server, tid)
    turns = await recent(server, tid)
    messages = []
    for turn in reversed(turns):
        if turn["status"] != "completed":
            continue
        for item in turn["items"]:
            if item["type"] == "userMessage":
                role = "user"
                text = "\n".join(p["text"] for p in item["content"] if p["type"] == "text")
            elif item["type"] == "agentMessage" and item.get("phase") != "commentary":
                role, text = "assistant", item["text"]
            else:
                continue
            if text.strip():
                messages.append((role, safe(text[:1200]) + ("…" if len(text) > 1200 else "")))
    busy = row["status"]["type"] not in ("notLoaded", "idle") or any(
        t["status"] == "inProgress" for t in turns)
    prior = turns[1]["id"] if len(turns) >= 2 and turns[0]["status"] == "interrupted" else ""
    return Preview(tid, turns[0]["id"] if turns else "", tuple(messages[-6:]), busy, prior)
