"""Model interface shared by chat, rolling summaries and model comparisons."""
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
    @staticmethod
    def input_bound(text):
        # Conservative byte fallback for Qwen plus message formatting.
        return len(text.encode("utf-8")) + 16

    @staticmethod
    def generate(messages, *, model, context_size, max_tokens, structured, benchmark):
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
            result = ollama.chat(model=model, messages=messages, options=options, **extras)
        except (ConnectionError, ollama.ResponseError) as exc:
            raise ModelError(str(exc)) from exc
        text = result["message"]["content"]
        if not text or not text.strip():
            raise ModelError("The model returned an empty reply.")
        return Reply(text, (result.get("prompt_eval_count"), result.get("eval_count")),
                     result.get("done_reason") == "length")


PROVIDERS = {"ollama": OllamaProvider()}


def provider():
    if config.PROVIDER not in PROVIDERS:
        raise ModelError(f"Unsupported provider: {config.PROVIDER}")
    return PROVIDERS[config.PROVIDER]


def input_bound(text):
    return provider().input_bound(text)


def generate(messages, *, model=None, context_size=None, max_tokens=None,
             structured=False, benchmark=False):
    return provider().generate(
        messages, model=model or config.MODEL,
        context_size=context_size or config.CONTEXT_SIZE,
        max_tokens=max_tokens or config.REPLY_RESERVE,
        structured=structured, benchmark=benchmark,
    )
