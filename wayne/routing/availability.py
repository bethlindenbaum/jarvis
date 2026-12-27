"""Trial-only Codex health. Never store account payloads or failed prompts."""
import asyncio
from dataclasses import dataclass

from wayne.providers import codex_chat
from wayne.providers.codex_adapter import UsageLimit, RateLimit


@dataclass
class Cloud:
    connection: codex_chat.Connection | None = None
    blocked: bool = False
    remaining: int | None = None
    allowed: bool | None = None

    async def close(self):
        connection, self.connection = self.connection, None
        if connection:
            await connection.close()

    async def connect(self):
        await self.close()
        try:
            self.connection = codex_chat.Connection(codex_chat.STARTER.read_text().strip())
            await self.connection.connect()
        except codex_chat.FAILURES as error:
            await self.pause(error)
            return
        print("Codex connected. No chat message sent.")

    async def pause(self, error):
        if isinstance(error, UsageLimit):
            self.blocked = True
            print("Codex usage limit reached. Wait for your allowance to reset.")
        elif isinstance(error, RateLimit):
            print("Codex rate limited. Wait before reconnecting.")
        elif isinstance(error, TimeoutError):
            print("Codex timed out.")
        else:
            print("Codex unavailable or interrupted.")
        await self.close()
        print("Codex paused. Use /routing reconnect when ready. No automatic retry.")

    async def check(self):
        self.remaining = self.allowed = None
        if not self.connection or self.connection.server is None:
            return
        try:
            async with asyncio.timeout(8):
                result = await self.connection.server.call("account/rateLimits/read")
        except codex_chat.FAILURES as error:
            await self.pause(error)
            return
        if not isinstance(result, dict):
            return
        allowed = result.get("ordinaryUsageAllowed")
        if type(allowed) is bool:
            self.allowed = allowed
            self.blocked = not allowed
        buckets = result.get("rateLimitsByLimitId")
        bucket = buckets.get("codex") if isinstance(buckets, dict) else None
        if not isinstance(bucket, dict):
            bucket = result.get("rateLimits")
        if not isinstance(bucket, dict) or bucket.get("limitId") not in (None, "codex"):
            return
        windows = [bucket.get(key) for key in ("primary", "secondary")]
        used = [w.get("usedPercent") for w in windows if isinstance(w, dict)]
        valid = [n for n in used if type(n) is int and 0 <= n <= 100]
        if valid:
            self.remaining = 100 - max(valid)

    def report(self):
        if not self.connection or self.connection.server is None:
            print("Codex paused. Use /routing reconnect.")
        status = "blocked" if self.blocked else "allowed" if self.allowed else "unknown"
        print(f"Codex included usage: {status}.")
        if self.remaining is not None:
            print(f"Lowest remaining Codex window: {self.remaining}%.")
