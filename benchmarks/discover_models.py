"""Read application model metadata only. No dialogue, sample or thread access."""
import asyncio
from tempfile import TemporaryDirectory

import httpx

from wayne.providers.codex_adapter import open_server


async def catalog(server):
    cursor = None
    seen = set()
    models = {}
    while True:
        page = await server.call("model/list", cursor=cursor, includeHidden=False)
        for model in page["data"]:
            if not model.get("hidden"):
                models[model["model"]] = (
                    model["defaultReasoningEffort"],
                    [item["reasoningEffort"] for item in model["supportedReasoningEfforts"]],
                    model["isDefault"])
        cursor = page.get("nextCursor")
        if not cursor:
            return models
        if cursor in seen:
            raise ValueError("Repeated model cursor")
        seen.add(cursor)


async def discover():
    with TemporaryDirectory() as cwd:
        async with open_server(cwd, experimental=True) as server, asyncio.timeout(30):
            for name, (default, efforts, selected) in (await catalog(server)).items():
                print(name, default, efforts, "default" if selected else "")
    response = httpx.get("http://127.0.0.1:11434/api/tags", trust_env=False, timeout=5)
    response.raise_for_status()
    for model in response.json()["models"]:
        if not model.get("remote_host") and not model.get("remote_model"):
            print("Ollama", model["model"])


if __name__ == "__main__":
    asyncio.run(discover())
