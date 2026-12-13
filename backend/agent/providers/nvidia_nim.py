from openai import AsyncOpenAI

from agent.tools.tavily_search import tool
from app.core.config import cfg

client: AsyncOpenAI | None = None


async def stream(messages: list, tools: bool):
    global client
    if not cfg.nvidia_api_key:
        raise RuntimeError("AI unavailable")
    if client is None:
        client = AsyncOpenAI(
            base_url=cfg.nvidia_base_url,
            api_key=cfg.nvidia_api_key,
            timeout=20,
            max_retries=1,
        )
    kwargs: dict = {"tools": [tool], "tool_choice": "auto"} if tools else {}
    response = await client.chat.completions.create(
        model=cfg.nvidia_model,
        messages=messages,
        max_tokens=cfg.nvidia_max_tokens,
        stream=True,
        **kwargs,
    )
    async with response:
        async for chunk in response:
            if chunk.choices:
                yield chunk.choices[0].delta
