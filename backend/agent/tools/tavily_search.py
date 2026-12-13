import html
import re
from urllib.parse import urlparse

import httpx

from app.core.config import cfg

tool = {
    "type": "function",
    "function": {
        "name": "search_web",
        "description": "Find current public facts. Use only public keywords, never names of participants, meeting identifiers or private information.",
        "parameters": {
            "type": "object",
            "properties": {"query": {"type": "string"}},
            "required": ["query"],
            "additionalProperties": False,
        },
    },
}


def clean(s: str):
    return re.sub(r"<[^>]*>|[\x00-\x1f]", " ", html.unescape(s)).strip()


async def search_web(query: str, max_results: int = 5) -> list[dict]:
    if (
        not cfg.tavily_api_key
        or not query.strip()
        or len(query) > 250
        or re.search(r"@|https?://|\d{7}|\b\w{3}-\w{4}-\w{3}\b", query, re.IGNORECASE)
    ):
        raise ValueError("Search unavailable")
    async with httpx.AsyncClient(timeout=7) as client:
        response = await client.post(
            "https://api.tavily.com/search",
            headers={"Authorization": "Bearer " + cfg.tavily_api_key},
            json={
                "query": query,
                "max_results": min(max_results, 8),
                "search_depth": "basic",
            },
        )
        response.raise_for_status()
    links = []
    for item in response.json()["results"][:max_results]:
        url = urlparse(item["url"])
        if url.scheme in ("https", "http") and url.hostname and not url.username:
            links.append(
                {
                    "url": url.geturl(),
                    "title": clean(item["title"])[:160] or url.hostname,
                    "content": clean(item["content"])[:1200],
                    "score": item.get("score"),
                }
            )
    if not links:
        raise ValueError("No results")
    return links
