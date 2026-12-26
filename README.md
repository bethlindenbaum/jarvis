# Wayne · JARVIS

Wayne is a personal engineering assistant built in Python. The current version runs in a terminal, talks to a local Ollama model and remembers selected facts across sessions. The long-term goal is a conversational partner that can explain concepts, investigate code, propose changes for approval and interact with a Mac by voice and gesture.

[Architecture](ARCHITECTURE.md) · [Roadmap](ROADMAP.md) · [Model benchmarks](BENCHMARKS.md) · [Optional ideas](FUTURE_IDEAS.md)

## Run locally

From the project root, with Python 3.13 and the Ollama application running, use these commands for a fresh setup.

```sh
python3 -m venv .venv
source .venv/bin/activate
python -m pip install ollama==0.6.5
ollama pull qwen3:4b-instruct
python database.py
python main.py
```

For an existing installation, run `.venv/bin/python main.py`. In `config.py`, `MODEL` selects the chat model. `MEMORY_MODEL` independently selects the exact installed Ollama tag for local memory processing. Wayne checks this tag on 127.0.0.1:11434 before each memory request. Restart Wayne after changing settings.

| Command | What it shows or changes |
| --- | --- |
| `/memory` or `/memories` | Saved preferences and project facts |
| `/summary` | Latest saved recap |
| `/history` | Current conversation and any rolling notes |
| `/context` | Last model request for a chat reply |
| `/tokens` | Token counts for the last model reply |
| `/clear` | Discards this chat, retaining saved facts and the previous recap |
| `exit` | Attempts to summarize the conversation and closes Wayne |

Ask “Where did we leave off?” to retrieve the last recap. Use `.venv/bin/python database.py --help` for manual memory management.

## Data and testing

Wayne may save explicit preferences, corrections, current project information and a generated recap in `data/wayne.db`. The database is local, unencrypted SQLite and excluded from Git. Avoid entering secrets. Recaps are approximate and can contain mistakes. Removing a fact does not erase mentions in the separate recap.

Run `.venv/bin/python -m unittest discover -v` for the full suite. Live tests require Ollama and the configured model. Model outputs can vary. Database tests use temporary storage.
