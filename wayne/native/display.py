"""Terminal presentation and signal handling for one native turn."""
import asyncio
import signal
import sys
from time import monotonic

from personality import ASSISTANT_NAME
from wayne.brain import ModelError
from wayne.native.history import safe
from wayne.providers.codex_adapter import TurnTimeout


class Display:
    def __init__(self):
        self.started = monotonic()
        self.first = None

    def emit(self, chunk):
        if self.first is None:
            self.first = monotonic() - self.started
            if sys.stdout.isatty():
                print("\r" + " " * 50 + "\r", end="")
            print(f"{ASSISTANT_NAME}: ", end="")
        print(safe(chunk), end="", flush=True)

    async def waiting(self):
        while self.first is None:
            elapsed = int(monotonic() - self.started)
            if sys.stdout.isatty():
                print(f"\rThinking… {elapsed}s  (Ctrl+C to stop)", end="", flush=True)
            await asyncio.sleep(1)


async def respond(session, prompt):
    display = Display()
    session.emit = display.emit
    loop = asyncio.get_running_loop()
    task = asyncio.create_task(session.send(prompt))
    indicator = asyncio.create_task(display.waiting())
    stopped = False

    def stop(*_):
        nonlocal stopped
        if not stopped and session.chat and session.chat.active:
            stopped = True
            loop.call_soon_threadsafe(task.cancel)
        elif not stopped:
            loop.call_soon_threadsafe(print, "\nWaiting for Codex to start or verify this turn.")

    previous = signal.signal(signal.SIGINT, stop)
    reason = None
    try:
        answer = await task
        if display.first is None:
            display.emit(answer)
    except asyncio.CancelledError:
        if not stopped or asyncio.current_task().cancelling():
            raise
        reason = "Stopped by request."
    except TurnTimeout as error:
        reason = str(error)
    finally:
        signal.signal(signal.SIGINT, previous)
        session.emit = None
        indicator.cancel()
        await asyncio.gather(indicator, return_exceptions=True)
        if display.first is not None or sys.stdout.isatty():
            print()
    if reason:
        print(reason, "Any text above is incomplete.")
        if not await session.cancelled():
            raise ModelError("Interruption unconfirmed. Check saved history before retrying.")
        print("Interruption verified. You can continue here. Nothing resent.")
    first = f"{display.first:.1f}s" if display.first is not None else "none"
    return f"First text {first}, total {monotonic()-display.started:.1f}s. " + (reason or "Completed.")
