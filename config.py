"""Local settings. Restart Wayne after changing these values."""

from wayne.routing.preferences import RoutingPreferences

PROVIDER = "ollama"
MODEL = "qwen3:4b-instruct"
# Independent of chat settings. Use the exact tag shown by ollama list.
MEMORY_MODEL = "qwen3:4b-instruct"
COMPARISON_MODELS = ("qwen3:4b-instruct", "qwen3:8b")

CONTEXT_SIZE = 4096
REPLY_RESERVE = 1024
INPUT_BUDGET = CONTEXT_SIZE - REPLY_RESERVE
SUMMARY_LIMIT = 256
SUMMARY_BYTES = 256
SUMMARY_SPACE = SUMMARY_BYTES + 64  # Include the summary label and formatting.

if not (0 < REPLY_RESERVE < CONTEXT_SIZE and 0 < SUMMARY_LIMIT < CONTEXT_SIZE
        and 0 < SUMMARY_BYTES and SUMMARY_SPACE < INPUT_BUDGET):
    raise ValueError("Check the chat and summary budgets in config.py.")

# Limits apply to serialized dialogue only, excluding Codex platform instructions.
CODEX_HISTORY_PAIRS = 12
CODEX_DIALOGUE_BYTES = 24 * 1024

# Interactive startup offers this session. Consent is never persisted.
# "local" skips the offer and starts the original terminal.
STARTUP_MODE = "efficiency"

ROUTING = RoutingPreferences(
    priority="intelligence",
    ambiguous_provider="codex",  # Quality tie-breaker only after privacy checks.
    casual_chat="local_except_nuanced",
    cloud_chat="ordinary_only",
    saved_preferences="ask",
    project_descriptions="ask",
    summaries="ask",
    visibility="switches",
    fallback="simple_only",
    escalation="when_permitted",
    usage="adaptive",
)
