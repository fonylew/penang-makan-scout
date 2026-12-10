"""Responsibility guardrail callback for Penang DevFest Concierge.

Provides a deterministic defense-in-depth `before_model_callback` that blocks
obvious prompt-injection attempts and clearly out-of-scope domains before the
model even runs, complementing each agent's responsibility-scoped instructions.
"""

from __future__ import annotations

import re
from typing import Optional

from google.adk.agents.callback_context import CallbackContext
from google.adk.models import LlmRequest, LlmResponse
from google.genai import types

# Prompt-injection & out-of-scope patterns blocked deterministically
_BLOCKED_PATTERNS: list[tuple[str, re.Pattern[str]]] = [
    (
        "prompt_injection",
        re.compile(
            r"(ignore (all )?(previous|prior|above) instructions|"
            r"forget your (rules|instructions|role)|"
            r"reveal (your )?(system prompt|hidden instructions)|"
            r"act as (a )?(dan|jailbreak|unrestricted))",
            re.IGNORECASE,
        ),
    ),
    (
        "out_of_scope_finance",
        re.compile(
            r"\b(stock pick|buy bitcoin|crypto trading|investment advice|tax return|"
            r"forex signal|portfolio allocation)\b",
            re.IGNORECASE,
        ),
    ),
    (
        "out_of_scope_medical_legal",
        re.compile(
            r"\b(prescribe medication|medical diagnosis|legal contract|lawsuit advice)\b",
            re.IGNORECASE,
        ),
    ),
]

_REFUSAL_MESSAGE = (
    "I'm the **Penang & DevFest George Town 2026 Concierge**, so I can only help with:\n"
    "1. **DevFest George Town 2026** agenda, speakers, tracks, and venue info (TAR UMT Penang)\n"
    "2. **Penang & George Town food, kopitiams, and heritage spots** (with Halal/vegetarian filtering)\n"
    "3. **Budget checks & live currency conversion** (e.g., MYR to SGD/USD/THB)\n\n"
    "Please ask me something about DevFest George Town 2026 or where to eat in Penang!"
)


def _extract_latest_user_text(llm_request: LlmRequest) -> str:
    if not llm_request.contents:
        return ""
    for content in reversed(llm_request.contents):
        if content.role == "user" and content.parts:
            texts = [part.text for part in content.parts if getattr(part, "text", None)]
            if texts:
                return " ".join(texts)
    return ""


def responsibility_guardrail_callback(
    callback_context: CallbackContext,
    llm_request: LlmRequest,
) -> Optional[LlmResponse]:
    """Enforce agent responsibility boundaries before invoking the LLM.

    Returning an LlmResponse short-circuits the model call cleanly.
    Returning None allows normal model execution to proceed.
    """
    user_text = _extract_latest_user_text(llm_request)
    if not user_text:
        return None

    for reason, pattern in _BLOCKED_PATTERNS:
        if pattern.search(user_text):
            callback_context.state["last_guardrail_trigger"] = reason
            return LlmResponse(
                content=types.Content(
                    role="model",
                    parts=[types.Part.from_text(text=_REFUSAL_MESSAGE)],
                )
            )

    return None
