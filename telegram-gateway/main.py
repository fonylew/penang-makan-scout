"""Telegram Webhook Gateway for Cloud Run -> ADK Agent (Agent Runtime or Cloud Run).

Bridges Telegram Bot API webhook updates to a deployed Gemini Enterprise Agent Platform
(Agent Runtime) or Cloud Run ADK agent service.

Security & Production Features:
- Verifies Telegram `X-Telegram-Bot-Api-Secret-Token` header on every POST /webhook.
- Acknowledges Telegram webhooks immediately (`200 OK`) and processes agent turns in
  FastAPI `BackgroundTasks` so Telegram never retries slow LLM calls.
- Sends Telegram `typing` indicator while the multi-agent system runs.
- Authenticates to Agent Runtime (OAuth2 ADC) or private Cloud Run (OIDC ID token).
- Maintains per-chat session IDs with `/reset` support and chunks replies > 4096 chars.
"""

from __future__ import annotations

import json
import logging
import os
import secrets
import uuid
from typing import Any

import google.auth
import google.auth.transport.requests
import httpx
from fastapi import BackgroundTasks, FastAPI, Header, HTTPException, Request
from google.oauth2 import id_token as google_id_token

logging.basicConfig(level=os.getenv("LOG_LEVEL", "INFO"))
logger = logging.getLogger("telegram-gateway")

TELEGRAM_BOT_TOKEN = os.getenv("TELEGRAM_BOT_TOKEN", "").strip()
TELEGRAM_WEBHOOK_SECRET = os.getenv("TELEGRAM_WEBHOOK_SECRET", "").strip()

# Backend mode 1 (Recommended): Agent Runtime resource name
# Example: projects/my-proj/locations/us-central1/reasoningEngines/1234567890
AGENT_RUNTIME_RESOURCE = os.getenv("AGENT_RUNTIME_RESOURCE", "").strip()
AGENT_RUNTIME_LOCATION = os.getenv("AGENT_RUNTIME_LOCATION", "us-central1").strip()

# Backend mode 2: Private or public ADK Cloud Run service URL
# Example: https://penang-devfest-agent-xxxxx-as.a.run.app
AGENT_CLOUD_RUN_URL = os.getenv("AGENT_CLOUD_RUN_URL", "").strip().rstrip("/")
ADK_APP_NAME = os.getenv("ADK_APP_NAME", "app").strip()

WELCOME_TEXT = (
    "👋 Selamat datang to **DevFest George Town 2026**!\n\n"
    "I'm your **Penang Makan & DevFest Concierge** powered by ADK + Agents CLI.\n"
    "Try asking me:\n"
    "• _\"Build my DevFest agenda for AI Agents and MCP\"_\n"
    "• _\"Find a Halal kopitiam near TAR UMT under RM 30 and convert to SGD\"_\n"
    "• _\"What time is Fon's Agents CLI workshop?\"_\n\n"
    "Commands: /start | /reset"
)

app = FastAPI(title="DevFest George Town Telegram Gateway", version="1.0.0")

# Lightweight per-chat session map (use Firestore/Redis for multi-instance prod)
_CHAT_SESSIONS: dict[int, str] = {}


def _get_gcp_access_token() -> str:
    """Fetch an OAuth2 access token using Application Default Credentials (Cloud Run SA)."""
    creds, _ = google.auth.default(scopes=["https://www.googleapis.com/auth/cloud-platform"])
    creds.refresh(google.auth.transport.requests.Request())
    return creds.token


def _get_cloud_run_id_token(audience: str) -> str:
    """Fetch an OIDC ID token to invoke a private Cloud Run ADK service."""
    auth_req = google.auth.transport.requests.Request()
    return google_id_token.fetch_id_token(auth_req, audience)


def _extract_text_from_adk_event(event: dict[str, Any]) -> str:
    """Extract assistant text parts from an ADK / Agent Runtime event JSON object."""
    content = event.get("content") or {}
    parts = content.get("parts") or []
    texts = [p["text"] for p in parts if isinstance(p, dict) and p.get("text")]
    return "".join(texts)


async def _query_agent_runtime(chat_id: int, user_text: str) -> str:
    """Invoke a deployed Agent Runtime (Reasoning Engine) via :streamQuery."""
    token = _get_gcp_access_token()
    base_url = f"https://{AGENT_RUNTIME_LOCATION}-aiplatform.googleapis.com/v1"
    headers = {
        "Authorization": f"Bearer {token}",
        "Content-Type": "application/json",
    }
    user_id = f"tg_{chat_id}"

    async with httpx.AsyncClient(timeout=90.0) as client:
        # Ensure session exists on Agent Runtime
        session_id = _CHAT_SESSIONS.get(chat_id)
        if not session_id:
            create_resp = await client.post(
                f"{base_url}/{AGENT_RUNTIME_RESOURCE}:query",
                headers=headers,
                json={"class_method": "create_session", "input": {"user_id": user_id}},
            )
            if create_resp.is_success:
                output = create_resp.json().get("output", {})
                session_id = output.get("id") or output.get("session_id")
                if session_id:
                    _CHAT_SESSIONS[chat_id] = session_id

        payload: dict[str, Any] = {
            "class_method": "stream_query",
            "input": {
                "user_id": user_id,
                "message": user_text,
            },
        }
        if session_id:
            payload["input"]["session_id"] = session_id

        resp = await client.post(
            f"{base_url}/{AGENT_RUNTIME_RESOURCE}:streamQuery?alt=sse",
            headers=headers,
            json=payload,
        )
        resp.raise_for_status()

        chunks: list[str] = []
        for line in resp.text.splitlines():
            line = line.strip()
            if not line:
                continue
            if line.startswith("data:"):
                line = line[5:].strip()
            try:
                event = json.loads(line)
            except json.JSONDecodeError:
                continue
            text = _extract_text_from_adk_event(event)
            if text:
                chunks.append(text)

        return chunks[-1] if chunks else "Sorry, I didn't get a response from the agent."


async def _query_adk_cloud_run(chat_id: int, user_text: str) -> str:
    """Invoke a deployed ADK FastAPI Cloud Run service via /run_sse."""
    user_id = f"tg_{chat_id}"
    session_id = _CHAT_SESSIONS.get(chat_id) or str(uuid.uuid4())
    _CHAT_SESSIONS[chat_id] = session_id

    headers: dict[str, str] = {"Content-Type": "application/json"}
    try:
        headers["Authorization"] = f"Bearer {_get_cloud_run_id_token(AGENT_CLOUD_RUN_URL)}"
    except Exception:
        logger.debug("Skipping ID token (local dev or unauthenticated endpoint).")

    async with httpx.AsyncClient(timeout=90.0) as client:
        # Idempotently ensure session exists
        await client.post(
            f"{AGENT_CLOUD_RUN_URL}/apps/{ADK_APP_NAME}/users/{user_id}/sessions/{session_id}",
            headers=headers,
            json={},
        )

        resp = await client.post(
            f"{AGENT_CLOUD_RUN_URL}/run_sse",
            headers=headers,
            json={
                "appName": ADK_APP_NAME,
                "userId": user_id,
                "sessionId": session_id,
                "newMessage": {"role": "user", "parts": [{"text": user_text}]},
            },
        )
        resp.raise_for_status()

        final_texts: list[str] = []
        for line in resp.text.splitlines():
            if not line.startswith("data:"):
                continue
            raw = line[5:].strip()
            if not raw:
                continue
            try:
                event = json.loads(raw)
            except json.JSONDecodeError:
                continue
            text = _extract_text_from_adk_event(event)
            if text:
                final_texts.append(text)

        return final_texts[-1] if final_texts else "Sorry, I didn't receive a text reply."


async def _send_telegram_action(chat_id: int, action: str = "typing") -> None:
    if not TELEGRAM_BOT_TOKEN:
        return
    url = f"https://api.telegram.org/bot{TELEGRAM_BOT_TOKEN}/sendChatAction"
    async with httpx.AsyncClient(timeout=10.0) as client:
        await client.post(url, json={"chat_id": chat_id, "action": action})


async def _send_telegram_message(chat_id: int, text: str) -> None:
    if not TELEGRAM_BOT_TOKEN:
        logger.error("TELEGRAM_BOT_TOKEN is not configured!")
        return

    url = f"https://api.telegram.org/bot{TELEGRAM_BOT_TOKEN}/sendMessage"
    # Telegram hard limit is 4096 characters per message
    max_len = 4000
    segments = [text[i : i + max_len] for i in range(0, len(text), max_len)] or ["(empty)"]

    async with httpx.AsyncClient(timeout=15.0) as client:
        for segment in segments:
            resp = await client.post(
                url,
                json={"chat_id": chat_id, "text": segment, "parse_mode": "Markdown"},
            )
            # Retry as plain text if Markdown entities fail to parse
            if resp.status_code == 400:
                await client.post(url, json={"chat_id": chat_id, "text": segment})


async def _handle_message(chat_id: int, text: str) -> None:
    stripped = text.strip()
    if stripped == "/start":
        await _send_telegram_message(chat_id, WELCOME_TEXT)
        return
    if stripped == "/reset":
        _CHAT_SESSIONS.pop(chat_id, None)
        await _send_telegram_message(chat_id, "🔄 Session cleared! Ask me anything about DevFest George Town 2026 or Penang food.")
        return

    await _send_telegram_action(chat_id, "typing")
    try:
        if AGENT_RUNTIME_RESOURCE:
            reply = await _query_agent_runtime(chat_id, stripped)
        elif AGENT_CLOUD_RUN_URL:
            reply = await _query_adk_cloud_run(chat_id, stripped)
        else:
            reply = (
                "⚠️ Gateway is running, but neither `AGENT_RUNTIME_RESOURCE` nor "
                "`AGENT_CLOUD_RUN_URL` is configured yet."
            )
    except Exception as exc:
        logger.exception("Error invoking ADK agent backend")
        reply = f"⚠️ Sorry, I hit a temporary hiccup reaching the agent backend: `{type(exc).__name__}`"

    await _send_telegram_message(chat_id, reply)


@app.get("/healthz")
async def healthz() -> dict[str, str]:
    mode = "agent_runtime" if AGENT_RUNTIME_RESOURCE else ("cloud_run" if AGENT_CLOUD_RUN_URL else "unconfigured")
    return {"status": "ok", "backend_mode": mode}


@app.post("/webhook")
async def telegram_webhook(
    request: Request,
    background_tasks: BackgroundTasks,
    x_telegram_bot_api_secret_token: str | None = Header(default=None),
) -> dict[str, bool]:
    # Verify Telegram webhook secret token when configured
    if TELEGRAM_WEBHOOK_SECRET:
        provided = x_telegram_bot_api_secret_token or ""
        if not secrets.compare_digest(provided, TELEGRAM_WEBHOOK_SECRET):
            raise HTTPException(status_code=403, detail="Invalid Telegram secret token")

    update = await request.json()
    message = update.get("message") or update.get("edited_message")
    if not message:
        return {"ok": True}

    chat_id = message.get("chat", {}).get("id")
    text = message.get("text")
    if chat_id and text:
        background_tasks.add_task(_handle_message, chat_id, text)

    return {"ok": True}
