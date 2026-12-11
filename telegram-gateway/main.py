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

import html
import json
import logging
import os
import re
import secrets
import uuid
from pathlib import Path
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

ASSETS_DIR = Path(__file__).resolve().parent / "assets"
AGENDA_IMAGE = ASSETS_DIR / "devfest-gt-agenda.jpg"
CAMPUS_MAP_IMAGE = ASSETS_DIR / "devfest-gt-campus-map.jpg"

AGENDA_CAPTION = (
    "📅 *DevFest George Town 2026 - Official 3-Track Agenda*\n"
    "10:00 AM - 5:40 PM (UTC+8) | Sat, 12 Dec 2026 | TAR UMT Penang\n"
    "• Track 1: Talks & Demos\n"
    "• Track 2 & Track 3: Hands-on Workshops\n"
    "• Vibe Coding Lounge (4.5 hrs): Win 5 Google AI Pro vouchers!"
)

CAMPUS_MAP_CAPTION = (
    "🗺️ *TAR UMT Penang - Venue Guide (Campus Map)*\n"
    "• Event Space: *Block M (Building 9)*\n"
    "• Directions: From the Guard House, turn right then head straight north to Building 9.\n"
    "• Canteen: *Building 13* (west side)\n"
    "• Google Maps: Search `Block M TAR UMT Penang`"
)

_MAP_QUERY_RE = re.compile(
    r"\b(map|venue|campus|block\s*m|guard\s*house|canteen|where\s+is|directions?|location|building|tar\s*umt)\b",
    re.IGNORECASE,
)
_AGENDA_QUERY_RE = re.compile(
    r"\b(agenda|schedule|track\s*[123]?|tracks|timetable|session|sessions|speaker|speakers|devfest|event|workshop|lounge|closing)\b",
    re.IGNORECASE,
)

WELCOME_TEXT = (
    "👋 Selamat datang to **DevFest George Town 2026**!\n\n"
    "I'm your **Penang Makan Scout & DevFest Concierge** powered by Gemini 4 Hydrogen + ADK + Agents CLI.\n"
    "Try asking me:\n"
    "• _\"Build my DevFest agenda for AI Agents and MCP\"_\n"
    "• _\"Which track is Fon's workshop on?\"_\n"
    "• _\"Where is Block M on the TAR UMT campus map?\"_\n"
    "• _\"Find a Halal kopitiam near TAR UMT under RM 30 and convert to SGD\"_\n\n"
    "Quick commands: /agenda | /map | /reset | /start"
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


def _markdown_to_telegram_html(text: str) -> str:
    """Convert standard LLM Markdown to Telegram-supported HTML.

    Telegram's legacy 'Markdown' mode fails (400) on **bold**, ### headings,
    snake_case underscores, and links, causing raw Markdown syntax to appear.
    HTML mode only requires escaping &, <, > and reliably renders rich text.
    """
    placeholders: list[str] = []

    def _store(html_snippet: str) -> str:
        token = f"\x00PH{len(placeholders)}\x00"
        placeholders.append(html_snippet)
        return token

    # 1. Extract fenced code blocks first so inner content is untouched
    def _replace_code_block(match: re.Match[str]) -> str:
        code = html.escape(match.group(1).strip("\n"))
        return _store(f"<pre><code>{code}</code></pre>")

    text = re.sub(r"```(?:[a-zA-Z0-9_+-]+)?\n(.*?)```", _replace_code_block, text, flags=re.S)

    # 2. Extract inline code spans
    def _replace_inline_code(match: re.Match[str]) -> str:
        code = html.escape(match.group(1))
        return _store(f"<code>{code}</code>")

    text = re.sub(r"`([^`\n]+)`", _replace_inline_code, text)

    # 3. Extract Markdown links [label](url) before escaping & inline formatting
    def _replace_link(match: re.Match[str]) -> str:
        label = html.escape(match.group(1))
        href = html.escape(match.group(2), quote=True)
        return _store(f'<a href="{href}">{label}</a>')

    text = re.sub(r"\[([^\]]+)\]\((https?://[^\s)]+)\)", _replace_link, text)

    # 4. Escape raw HTML characters in the remaining text
    text = html.escape(text)

    # 5. Block-level formatting (headings, horizontal rules, bullets, blockquotes)
    lines: list[str] = []
    for line in text.splitlines():
        if re.match(r"^\s*(?:-{3,}|\*{3,}|_{3,})\s*$", line):
            lines.append("──────────")
            continue
        heading = re.match(r"^\s*#{1,6}\s+(.*)$", line)
        if heading:
            lines.append(f"<b>{heading.group(1).strip()}</b>")
            continue
        quote = re.match(r"^\s*&gt;\s?(.*)$", line)
        if quote:
            lines.append(f"<blockquote>{quote.group(1)}</blockquote>")
            continue
        bullet = re.match(r"^(\s*)[*-]\s+(.*)$", line)
        if bullet:
            lines.append(f"{bullet.group(1)}• {bullet.group(2)}")
            continue
        lines.append(line)
    text = "\n".join(lines)

    # 6. Inline formatting: bold, strikethrough, italic (avoiding snake_case underscores)
    text = re.sub(r"\*\*(.+?)\*\*", r"<b>\1</b>", text, flags=re.S)
    text = re.sub(r"__(.+?)__", r"<b>\1</b>", text, flags=re.S)
    text = re.sub(r"~~(.+?)~~", r"<s>\1</s>", text, flags=re.S)
    text = re.sub(r"(?<!\*)\*([^*\n]+?)\*(?!\*)", r"<i>\1</i>", text)
    text = re.sub(r"(?<!\w)_([^_\n]+?)_(?!\w)", r"<i>\1</i>", text)

    # 7. Restore protected placeholders
    for idx, snippet in enumerate(placeholders):
        text = text.replace(f"\x00PH{idx}\x00", snippet)

    return text


def _chunk_text(text: str, max_len: int = 3800) -> list[str]:
    """Split long replies on newline boundaries before HTML conversion."""
    if not text:
        return ["(empty)"]
    if len(text) <= max_len:
        return [text]
    chunks: list[str] = []
    remaining = text
    while remaining:
        if len(remaining) <= max_len:
            chunks.append(remaining)
            break
        split_at = remaining.rfind("\n", 0, max_len)
        if split_at <= 0:
            split_at = max_len
        chunks.append(remaining[:split_at].rstrip())
        remaining = remaining[split_at:].lstrip("\n")
    return chunks


async def _send_telegram_message(chat_id: int, text: str) -> None:
    if not TELEGRAM_BOT_TOKEN:
        logger.error("TELEGRAM_BOT_TOKEN is not configured!")
        return

    url = f"https://api.telegram.org/bot{TELEGRAM_BOT_TOKEN}/sendMessage"
    segments = _chunk_text(text, max_len=3800)

    async with httpx.AsyncClient(timeout=15.0) as client:
        for segment in segments:
            html_segment = _markdown_to_telegram_html(segment)
            resp = await client.post(
                url,
                json={
                    "chat_id": chat_id,
                    "text": html_segment,
                    "parse_mode": "HTML",
                    "disable_web_page_preview": True,
                },
            )
            # Retry as plain text if HTML entities ever fail to parse
            if resp.status_code == 400:
                logger.warning("Telegram HTML parse failed (%s); falling back to plain text", resp.text)
                await client.post(url, json={"chat_id": chat_id, "text": segment})


async def _send_telegram_photo(chat_id: int, image_path: Path, caption: str) -> None:
    """Send a local bundled image (agenda or campus map) to Telegram via sendPhoto."""
    if not TELEGRAM_BOT_TOKEN or not image_path.exists():
        logger.warning("Skipping sendPhoto (missing token or file %s)", image_path)
        return
    url = f"https://api.telegram.org/bot{TELEGRAM_BOT_TOKEN}/sendPhoto"
    async with httpx.AsyncClient(timeout=25.0) as client:
        with image_path.open("rb") as fh:
            files = {"photo": (image_path.name, fh, "image/jpeg")}
            resp = await client.post(
                url,
                data={"chat_id": str(chat_id), "caption": caption, "parse_mode": "Markdown"},
                files=files,
            )
            if resp.status_code == 400:
                fh.seek(0)
                await client.post(
                    url,
                    data={"chat_id": str(chat_id), "caption": caption},
                    files={"photo": (image_path.name, fh, "image/jpeg")},
                )


async def _handle_message(chat_id: int, text: str) -> None:
    stripped = text.strip()
    lower = stripped.lower()

    if lower == "/start":
        await _send_telegram_message(chat_id, WELCOME_TEXT)
        return
    if lower == "/agenda":
        await _send_telegram_photo(chat_id, AGENDA_IMAGE, AGENDA_CAPTION)
        return
    if lower in ("/map", "/venue"):
        await _send_telegram_photo(chat_id, CAMPUS_MAP_IMAGE, CAMPUS_MAP_CAPTION)
        return
    if lower == "/reset":
        _CHAT_SESSIONS.pop(chat_id, None)
        await _send_telegram_message(chat_id, "🔄 Session cleared! Ask me anything about DevFest George Town 2026 or Penang food.")
        return

    # Hardcoded default visual helpers from gateway when user asks about the event or venue
    wants_map = bool(_MAP_QUERY_RE.search(stripped))
    wants_agenda = bool(_AGENDA_QUERY_RE.search(stripped))
    if wants_map:
        await _send_telegram_photo(chat_id, CAMPUS_MAP_IMAGE, CAMPUS_MAP_CAPTION)
    if wants_agenda:
        await _send_telegram_photo(chat_id, AGENDA_IMAGE, AGENDA_CAPTION)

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
