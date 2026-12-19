from openai import AsyncOpenAI

from agent.tools.tavily_search import tool
from app.core.config import cfg
from app.core.tracing import stage
from app.services.usage import record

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
    usage = None
    completed = False
    with stage(
        "gen_ai.inference",
        attrs={
            "langfuse.observation.type": "generation",
            "gen_ai.request.model": cfg.nvidia_model,
        },
    ) as span:
        try:
            response = await client.chat.completions.create(
                model=cfg.nvidia_model,
                messages=messages,
                max_tokens=cfg.nvidia_max_tokens,
                stream=True,
                stream_options={"include_usage": True},
                **kwargs,
            )
            async with response:
                async for chunk in response:
                    if chunk.usage is not None:
                        usage = chunk.usage
                    if chunk.choices:
                        yield chunk.choices[0].delta
            completed = True
        finally:
            if usage:
                span.set_attribute("gen_ai.usage.input_tokens", usage.prompt_tokens)
                span.set_attribute(
                    "gen_ai.usage.output_tokens", usage.completion_tokens
                )
            record(
                "llm",
                model=cfg.nvidia_model,
                completed=completed,
                inputTokens=usage.prompt_tokens if usage else None,
                outputTokens=usage.completion_tokens if usage else None,
            )
