"""Replay unique synthetic dialogues as offline suggestions. Never call a model."""
from dataclasses import replace

import config
from benchmarks.evaluate_conversation import NATURALNESS, SCENARIOS, TEACHING
from wayne.routing.eligibility import Request, Scope
from wayne.routing.ranking import Turn, suggest
from wayne.routing.registry import Status, catalog


def replay():
    providers = catalog()
    ready = {
        "ollama": replace(providers["ollama"], status=Status.INSTALLED),
        "codex": replace(providers["codex"], status=Status.CONNECTED, model="fixture"),
    }
    request = Request(scope=Scope.ORDINARY, cloud_chat_enabled=True)
    for suite, cases in (("baseline", SCENARIOS), ("teaching", TEACHING),
                         ("naturalness", NATURALNESS)):
        for name, turns in cases.items():
            previous = None
            for index, (text, _) in enumerate(turns, 1):
                result = suggest(text, request, ready, config.ROUTING, previous=previous)
                yield suite, name, index, result
                # Assume a completed reply solely for this synthetic trajectory.
                if result.provider:
                    previous = Turn(result.provider, result.task)


if __name__ == "__main__":
    for suite, name, index, result in replay():
        print(suite, name, index, result.provider, result.task.value if result.task else "-",
              result.reason)
