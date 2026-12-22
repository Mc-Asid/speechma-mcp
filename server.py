import os
import hmac
import json
from typing import Optional

import httpx
from mcp.server.fastmcp import FastMCP, Audio

SPEECHMA_BASE = "https://speechma.com/api/v1"
SPEECHMA_API_KEY = os.environ.get("SPEECHMA_API_KEY", "").strip()
MCP_ACCESS_TOKEN = os.environ.get("MCP_ACCESS_TOKEN", "").strip()
PORT = int(os.environ.get("PORT", "10000"))

if not SPEECHMA_API_KEY:
    raise RuntimeError("Missing SPEECHMA_API_KEY environment variable")
if not MCP_ACCESS_TOKEN:
    raise RuntimeError("Missing MCP_ACCESS_TOKEN environment variable")

mcp = FastMCP("Speechma TTS")


async def speechma_request(method: str, endpoint: str, **kwargs):
    headers = kwargs.pop("headers", {})
    headers["X-API-Key"] = SPEECHMA_API_KEY
    async with httpx.AsyncClient(timeout=90) as client:
        response = await client.request(
            method,
            f"{SPEECHMA_BASE}{endpoint}",
            headers=headers,
            **kwargs,
        )
    if response.status_code >= 400:
        try:
            detail = response.json()
        except Exception:
            detail = response.text[:1000]
        raise RuntimeError(f"Speechma API error ({response.status_code}): {detail}")
    return response


@mcp.tool()
async def speechma_list_voices(
    language: Optional[str] = None,
    gender: Optional[str] = None,
    tier: Optional[str] = None,
    limit: int = 50,
) -> str:
    """List Speechma voices. Optionally filter by language (e.g. French, Arabic, English), gender (Male/Female), tier (Basic/High), and limit."""
    params = {}
    if language:
        params["language"] = language
    response = await speechma_request("GET", "/voices", params=params)
    data = response.json()
    voices = data.get("voices", [])
    if gender:
        voices = [v for v in voices if str(v.get("gender", "")).lower() == gender.lower()]
    if tier:
        voices = [v for v in voices if str(v.get("tier", "")).lower() == tier.lower()]
    limit = max(1, min(int(limit), 100))
    return json.dumps({
        "total_matching": len(voices),
        "showing": min(limit, len(voices)),
        "voices": voices[:limit],
    }, ensure_ascii=False, indent=2)


@mcp.tool()
async def speechma_check_usage() -> str:
    """Check the Speechma subscription plan, monthly character usage, and remaining quota."""
    response = await speechma_request("GET", "/usage")
    return json.dumps(response.json(), ensure_ascii=False, indent=2)


@mcp.tool()
async def speechma_generate_speech(
    text: str,
    voice: str,
    pitch: int = 0,
    rate: int = 0,
    style: Optional[str] = None,
) -> list:
    """Generate one MP3 narration with Speechma. Use a valid voice_id from speechma_list_voices. Pitch and rate must be between -100 and 100."""
    if not text or not text.strip():
        raise ValueError("Text must not be empty")
    if len(text) > 10000:
        raise ValueError("Text exceeds the 10,000-character safety limit")
    if not voice or not voice.strip():
        raise ValueError("A Speechma voice_id is required")
    if not -100 <= pitch <= 100 or not -100 <= rate <= 100:
        raise ValueError("pitch and rate must be between -100 and 100")

    payload = {"text": text, "voice": voice, "pitch": pitch, "rate": rate}
    if style:
        payload["style"] = style
    response = await speechma_request("POST", "/tts", json=payload)
    remaining = response.headers.get("X-Chars-Remaining", "not supplied")
    used = response.headers.get("X-Chars-Used", str(len(text)))
    return [
        f"Speech generated successfully. Voice: {voice}. Characters used: {used}. Remaining quota: {remaining}.",
        Audio(data=response.content, format="mp3"),
    ]


@mcp.tool()
async def speechma_generate_batch(items: list[dict]) -> list:
    """Generate up to four MP3 narrations in one batch. Each item must contain text and voice; optional pitch, rate, and style are supported."""
    if not items:
        raise ValueError("Provide at least one item")
    if len(items) > 4:
        raise ValueError("Maximum 4 narrations per batch")
    results = []
    for index, item in enumerate(items, start=1):
        text = str(item.get("text", "")).strip()
        voice = str(item.get("voice", "")).strip()
        if not text or not voice:
            raise ValueError(f"Item {index} must contain non-empty text and voice")
        if len(text) > 10000:
            raise ValueError(f"Item {index} exceeds the 10,000-character safety limit")
        pitch = int(item.get("pitch", 0))
        rate = int(item.get("rate", 0))
        if not -100 <= pitch <= 100 or not -100 <= rate <= 100:
            raise ValueError(f"Item {index}: pitch and rate must be between -100 and 100")
        payload = {"text": text, "voice": voice, "pitch": pitch, "rate": rate}
        if item.get("style"):
            payload["style"] = str(item["style"])
        response = await speechma_request("POST", "/tts", json=payload)
        results.append(f"Batch item {index} — voice {voice}")
        results.append(Audio(data=response.content, format="mp3"))
    return results


class AuthAndHealthMiddleware:
    """Protect the MCP endpoint with a bearer token and expose a simple health check."""
    def __init__(self, app, token: str):
        self.app = app
        self.token = token

    async def __call__(self, scope, receive, send):
        if scope["type"] == "http":
            path = scope.get("path", "")
            if path == "/health":
                body = b'{"status":"ok","service":"speechma-mcp"}'
                await send({
                    "type": "http.response.start",
                    "status": 200,
                    "headers": [(b"content-type", b"application/json"), (b"content-length", str(len(body)).encode())],
                })
                await send({"type": "http.response.body", "body": body})
                return
            if path == "/mcp":
                headers = {k.lower(): v for k, v in scope.get("headers", [])}
                supplied = headers.get(b"authorization", b"").decode("utf-8", "ignore")
                expected = f"Bearer {self.token}"
                if not hmac.compare_digest(supplied, expected):
                    body = b"Unauthorized"
                    await send({
                        "type": "http.response.start",
                        "status": 401,
                        "headers": [
                            (b"content-type", b"text/plain"),
                            (b"content-length", str(len(body)).encode()),
                            (b"www-authenticate", b"Bearer"),
                        ],
                    })
                    await send({"type": "http.response.body", "body": body})
                    return
        await self.app(scope, receive, send)


# Streamable HTTP endpoint: https://YOUR-SERVICE.onrender.com/mcp
mcp_asgi_app = mcp.streamable_http_app(
    host="0.0.0.0",
    stateless_http=True,
    json_response=True,
)
app = AuthAndHealthMiddleware(mcp_asgi_app, MCP_ACCESS_TOKEN)


if __name__ == "__main__":
    import uvicorn
    uvicorn.run(app, host="0.0.0.0", port=PORT)
