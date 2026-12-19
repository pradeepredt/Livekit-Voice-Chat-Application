import asyncio
import json
from collections import defaultdict, deque

from agent.prompts import PROMPT
from agent.providers.nvidia_nim import stream
from agent.tools.tavily_search import search_web
from app.core.config import cfg, now
from app.core.security import limit
from app.core.tracing import stage
from app.services.usage import record

memory: dict[str, deque] = defaultdict(lambda: deque(maxlen=16))
locks: dict[str, asyncio.Lock] = defaultdict(asyncio.Lock)


def forget(mid: str):
    memory.pop(mid, None)
    locks.pop(mid, None)


async def answer(mid: str, name: str, text: str, links: list, status=None):
    async with locks[mid]:
        turns = memory[mid]
        mode = "voice" if status else "chat"
        question = {
            "role": "user",
            "content": json.dumps({"participant": name, "message": text}),
        }
        messages = [
            {
                "role": "system",
                "content": PROMPT
                + f" Current UTC date {now().date()}. Reply mode is {mode}. Search only with public keywords. Never put meeting data into searches. Links are attached separately.",
            },
            *turns,
            question,
        ]
        result = ""
        for step in range(2):
            args = ""
            call_id = ""
            func = ""
            async for delta in stream(messages, tools=step == 0):
                for call in delta.tool_calls or []:
                    if call.index == 0 and call.function:
                        func = call.function.name or func
                        call_id = call.id or call_id
                        args += call.function.arguments or ""
                if delta.content:
                    result += delta.content
                    yield delta.content
            if not args or step:
                break
            if status:
                await status("searching")
            try:
                await limit("search:" + mid, 10)
                query = json.loads(args)["query"]
                if func != "search_web" or any(
                    part in query.casefold().split() for part in name.casefold().split()
                ):
                    raise ValueError()
                with stage("tool.search_web", attrs={"langfuse.observation.type": "tool"}):
                    success = False
                    try:
                        results = await search_web(query, cfg.tavily_max_results)
                        success = True
                    finally:
                        record("tool", tool="search_web", success=success)
            except Exception:
                yield "I couldn’t verify current information. Please try the search again later."
                return
            links.extend({"url": r["url"], "title": r["title"]} for r in results)
            messages.extend(
                [
                    {
                        "role": "assistant",
                        "content": result or None,
                        "tool_calls": [
                            {
                                "type": "function",
                                "id": call_id,
                                "function": {"name": func, "arguments": args},
                            }
                        ],
                    },
                    {
                        "role": "tool",
                        "tool_call_id": call_id,
                        "content": json.dumps(results),
                    },
                ]
            )
            if status:
                await status("thinking")
        if result:
            turns.extend([question, {"role": "assistant", "content": result}])
