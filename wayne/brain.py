"""Model interface shared by chat, rolling summaries and model comparisons."""
from contextlib import closing
from dataclasses import dataclass

import config


class ModelError(Exception):
    """The selected provider couldn't complete a request."""


@dataclass(frozen=True)
class Reply:
    text: str
    usage: tuple[int | None, int | None]
    truncated: bool


class OllamaProvider:
    def __init__(self, *, local_only=False, timeout=None):
        self.timeout = timeout
        self.local_only = local_only

    @staticmethod
    def _local_client(model, *, timeout=None):
        import httpx
        import ollama

        host = "http://127.0.0.1:11434"
        try:
            response = httpx.get(host + "/api/tags", trust_env=False, timeout=5)
            response.raise_for_status()
            # The SDK can discard remote_host on cloud-backed aliases.
            entry = next((item for item in response.json()["models"]
                          if item.get("model") == model), None)
        except (httpx.HTTPError, ValueError, KeyError, TypeError, AttributeError) as exc:
            raise ModelError("Cannot verify the local memory model.") from exc
        if (not entry or "cloud" in model.lower() or entry.get("remote_host")
                or entry.get("remote_model")):
            raise ModelError("Memory requires an installed local Ollama model.")
        return ollama.Client(host=host, trust_env=False, follow_redirects=False, timeout=timeout)

    @staticmethod
    def input_bound(text):
        # Conservative byte fallback for Qwen plus message formatting.
        return len(text.encode("utf-8")) + 16

    def generate(self, messages, *, model, context_size, max_tokens, structured, benchmark):
        import httpx
        import ollama

        options = {"num_ctx": context_size, "num_predict": max_tokens}
        extras = {}
        if structured:
            extras["format"] = "json"
            options["temperature"] = 0
        if benchmark:
            extras["think"] = False
            options.update(temperature=0, seed=42)
        try:
            request = dict(model=model, messages=messages, options=options, **extras)
            if self.local_only:
                with closing(self._local_client(model, timeout=self.timeout)) as client:
                    result = client.chat(**request)
            else:
                result = ollama.chat(**request)
        except (ConnectionError, httpx.HTTPError, ollama.ResponseError) as exc:
            raise ModelError(str(exc)) from exc
        text = result["message"]["content"]
        if not text or not text.strip():
            raise ModelError("The model returned an empty reply.")
        return Reply(text, (result.get("prompt_eval_count"), result.get("eval_count")),
                     result.get("done_reason") == "length")


PROVIDERS = {"ollama": OllamaProvider()}


_MEMORY_PROVIDER = OllamaProvider(local_only=True)


def provider(*, purpose="chat"):
    if purpose in ("memory", "proposal"):
        return _MEMORY_PROVIDER
    if purpose != "chat":
        raise ModelError(f"Unknown request purpose: {purpose}")
    if config.PROVIDER not in PROVIDERS:
        raise ModelError(f"Unsupported provider: {config.PROVIDER}")
    return PROVIDERS[config.PROVIDER]


def input_bound(text, *, purpose="chat"):
    return provider(purpose=purpose).input_bound(text)


def generate(messages, *, purpose="chat", model=None, context_size=None, max_tokens=None,
             structured=False, benchmark=False):
    if purpose == "memory":
        model = config.MEMORY_MODEL
        if not model:
            raise ModelError("No local memory model configured.")
    return provider(purpose=purpose).generate(
        messages, model=model or config.MODEL,
        context_size=context_size or config.CONTEXT_SIZE,
        max_tokens=max_tokens or config.REPLY_RESERVE,
        structured=structured, benchmark=benchmark,
    )
