"""Tools for the Penang Makan & DevFest George Town 2026 multi-agent concierge."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any
from urllib.error import URLError
from urllib.request import Request, urlopen

DATA_DIR = Path(__file__).resolve().parent.parent / "data"


def _load_json(filename: str) -> Any:
    path = DATA_DIR / filename
    with path.open("r", encoding="utf-8") as fh:
        return json.load(fh)


def search_penang_makan(
    area: str = "",
    vibe: str = "",
    dietary: str = "",
    require_wifi: bool = False,
) -> dict[str, Any]:
    """Search Penang & George Town hawker stalls, kopitiams, and heritage cafes.

    Args:
        area: Optional neighborhood filter (e.g. "Tanjung Bungah", "TAR UMT",
            "Armenian Street", "Chulia Street", "George Town", "Gurney").
        vibe: Optional keyword for food type or atmosphere (e.g. "kopitiam",
            "nasi kandar", "cafe", "dessert", "hawker", "coffee").
        dietary: Optional dietary requirement (e.g. "halal", "pork-free", "vegetarian").
        require_wifi: Set True if the user asks for Wi-Fi / working cafe.

    Returns:
        Dictionary with matching spots including prices in MYR, ratings, and dietary tags.
    """
    spots: list[dict[str, Any]] = _load_json("penang_makan_spots.json")
    area_q = area.strip().lower()
    vibe_q = vibe.strip().lower()
    dietary_q = dietary.strip().lower()

    results = []
    for spot in spots:
        if require_wifi and not spot.get("wifi", False):
            continue

        spot_dietary = [d.lower() for d in spot.get("dietary", [])]
        if dietary_q:
            if dietary_q == "halal" and "halal" not in spot_dietary:
                continue
            elif dietary_q == "vegetarian" and not any(
                "vegetarian" in d for d in spot_dietary
            ):
                continue
            elif dietary_q == "pork-free" and "non-halal" in spot_dietary:
                continue

        searchable = " ".join(
            [
                spot["name"],
                spot["area"],
                spot["category"],
                spot["specialty"],
                spot["vibe"],
            ]
        ).lower()

        if area_q and area_q not in spot["area"].lower() and area_q not in searchable:
            # Allow "penang" or "george town" broadly if no exact street match
            if area_q not in ("penang", "george town", "georgetown"):
                continue

        if vibe_q and not any(tok in searchable for tok in vibe_q.split()):
            continue

        results.append(spot)

    # If strict area+vibe yielded nothing, relax vibe while ALWAYS keeping dietary & wifi filters
    if not results and (area_q or vibe_q):
        for spot in spots:
            if require_wifi and not spot.get("wifi", False):
                continue
            spot_dietary = [d.lower() for d in spot.get("dietary", [])]
            if dietary_q == "halal" and "halal" not in spot_dietary:
                continue
            if dietary_q == "vegetarian" and not any("vegetarian" in d for d in spot_dietary):
                continue
            if dietary_q == "pork-free" and "non-halal" in spot_dietary:
                continue
            results.append(spot)

    return {
        "status": "ok",
        "count": len(results),
        "spots": results,
    }


def get_conversion_rate(base: str, target: str) -> dict[str, Any]:
    """Fetch the latest currency exchange rate from the Hexarate API.

    Calls GET https://hexarate.paikama.co/api/rates/latest/{base}?target={target}

    Args:
        base: 3-letter ISO currency code to convert from (e.g. "MYR").
        target: 3-letter ISO currency code to convert to (e.g. "SGD", "USD", "THB").

    Returns:
        Dictionary containing base, target, exchange rate (mid), and timestamp.
    """
    base_code = base.strip().upper()
    target_code = target.strip().upper()
    url = f"https://hexarate.paikama.co/api/rates/latest/{base_code}?target={target_code}"

    try:
        req = Request(url, headers={"User-Agent": "penang-devfest-agent/1.0"})
        with urlopen(req, timeout=10) as resp:
            payload = json.loads(resp.read().decode("utf-8"))
        data = payload.get("data", payload)
        return {
            "status": "ok",
            "base": data.get("base", base_code),
            "target": data.get("target", target_code),
            "rate": data.get("mid"),
            "timestamp": data.get("timestamp"),
            "source": url,
        }
    except (URLError, TimeoutError, json.JSONDecodeError) as exc:
        return {
            "status": "error",
            "base": base_code,
            "target": target_code,
            "error": f"Failed to fetch live exchange rate: {exc}",
        }


def search_devfest_agenda(
    topic: str = "",
    speaker: str = "",
    session_type: str = "",
    track: str = "",
) -> dict[str, Any]:
    """Search the official DevFest George Town 2026 3-track agenda, speakers, and campus map details.

    Args:
        topic: Optional topic/interest keyword (e.g. "agents", "mcp", "antigravity",
            "tpu", "observability", "firebase", "maps", "kubernetes", "lunch", "vibe coding").
        speaker: Optional speaker name filter (e.g. "Fon", "Kamolphan", "Joshua", "Leong").
        session_type: Optional type filter ("Talk", "Workshop", "Talk/Demo", "Lounge", "General").
        track: Optional track filter ("Track 1", "Track 2", "Track 3", "Vibe Coding Lounge").

    Returns:
        Event metadata (including TAR UMT campus directions) plus matching DevFest George Town 2026 sessions.
    """
    data = _load_json("devfest_gt_2026_agenda.json")
    event = data["event"]
    sessions: list[dict[str, Any]] = data["sessions"]

    topic_q = topic.strip().lower()
    speaker_q = speaker.strip().lower()
    type_q = session_type.strip().lower()
    track_q = track.strip().lower()

    matched = []
    for session in sessions:
        if type_q and type_q not in session["type"].lower():
            continue
        if track_q and track_q not in session.get("track", "").lower():
            continue
        if speaker_q and speaker_q not in session["speaker"].lower():
            continue
        if topic_q:
            haystack = " ".join(
                [
                    session["title"],
                    session["speaker"],
                    session["summary"],
                    session["time"],
                    session.get("track", ""),
                    " ".join(session.get("tags", [])),
                ]
            ).lower()
            if not any(tok in haystack for tok in topic_q.split()):
                continue
        matched.append(session)

    # If filters were empty or too specific, return the full schedule so the agent can personalize
    if not matched and not speaker_q and not type_q and not track_q:
        matched = sessions

    return {
        "status": "ok",
        "event": event,
        "count": len(matched),
        "sessions": matched,
    }
