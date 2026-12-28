"""Bounded session state. Only completed ordinary replies can advance it."""
from collections import deque
from dataclasses import dataclass, field

from .ranking import Task, Turn


@dataclass
class Conversation:
    previous: Turn | None = None
    # Local display only. Never use this mixed-provider log to build a request.
    transcript: deque = field(default_factory=lambda: deque(maxlen=100))
    history: list = field(default_factory=list)
    topic_pairs: int = 0
    paused: tuple | None = None
    transferred: bool = False
    usage: tuple | None = None

    def topic(self):
        if not self.topic_pairs or len(self.history) < 2 * self.topic_pairs:
            return None
        return self.history[-2 * self.topic_pairs:]

    def commit(self, turn, dialogue, reply, *, reset=False, detour=False, transfer=False,
               resume=False, follow=False):
        """Use only what the provider actually saw. Never resurrect trimmed turns."""
        switched = self.previous is not None and turn.provider != self.previous.provider
        if resume:
            turn, saved, _ = self.paused
            self.topic_pairs = len(saved) // 2
            self.paused = None
        elif detour and self.previous.task is not Task.SIMPLE:
            self.paused = None
            saved = self.topic()
            if not self.transferred and self.topic_pairs <= 6 and saved:
                self.paused = (self.previous, saved, 1)
        elif self.paused:
            origin, turns, count = self.paused
            self.paused = ((origin, turns, count + 1)
                           if count < 2 and turn.task is Task.SIMPLE and not reset else None)
        self.history = dialogue + [dict(role="assistant", content=reply.text)]
        self.transcript.extend(self.history[-2:])
        if switched or detour or resume or reset:
            self.transferred = transfer
        self.topic_pairs = self.topic_pairs + 1 if resume or transfer or follow else 1
        self.previous = turn
        self.usage = reply.usage
