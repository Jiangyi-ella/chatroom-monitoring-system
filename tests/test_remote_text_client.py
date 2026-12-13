import json

import httpx
import pytest

from app.services.ai_clients import AIClient


@pytest.mark.asyncio
async def test_remote_text_service_result_is_normalized_for_task_flow():
    async def handler(request: httpx.Request) -> httpx.Response:
        assert request.url.path == "/review/text"
        assert request.method == "POST"
        assert json.loads(request.content) == {"text": "hello world"}
        return httpx.Response(
            200,
            json={
                "normalized_text": "hello world",
                "sensitive": True,
                "category": "scam",
                "action": "block",
                "hits": ["winner", "transfer"],
                "source": "swd",
            },
        )

    client = AIClient(
        text_service_url="http://text-node.local",
        transport=httpx.MockTransport(handler),
    )

    result = await client.classify_text("hello world")

    assert result["category"] == "rumor"
    assert result["is_rumor"] == 1
    assert result["review_action"] == "block"
    assert result["review_category"] == "scam"
    assert result["hits"] == ["winner", "transfer"]
