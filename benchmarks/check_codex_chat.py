"""Live synthetic check. Uses Codex subscription allowance only with --run."""
import argparse
import asyncio

from wayne.providers.codex_adapter import synthetic_chat


async def check():
    async with synthetic_chat() as chat:
        for prompt, expected in [
            ("My test project is called Kestrel. Its bus is 8 bits wide. Acknowledge briefly.", None),
            ("Correction, the bus is 16 bits wide. Acknowledge briefly.", None),
            ("Return only the project name and current bus width as NAME NUMBER.", "Kestrel 16"),
        ]:
            reply = await chat.reply(prompt)
            print(chat.model, reply.text, flush=True)
            if expected and reply.text.casefold() != expected.casefold():
                raise ValueError("Unexpected recall or formatting")
        task = asyncio.create_task(chat.reply("Explain digital logic in 15 paragraphs."))
        try:
            async with asyncio.timeout(10):
                while not chat.active and not task.done():
                    await asyncio.sleep(0.01)
        finally:
            task.cancel()
            await asyncio.gather(task, return_exceptions=True)
        print("Cancellation status:", chat.interrupt_status)
        if not task.cancelled() or chat.interrupt_status != "interrupted":
            raise RuntimeError("Interruption was not confirmed")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--run", action="store_true", required=True)
    parser.parse_args()
    asyncio.run(check())
