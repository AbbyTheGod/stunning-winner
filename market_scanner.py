import json
import requests
import logging
from config import GAMMA_API_HOST

logger = logging.getLogger(__name__)


def _parse_json_field(raw, convert_fn=None):
    """Safely parse a JSON-encoded string field from the API."""
    if not raw:
        return []
    if isinstance(raw, list):
        return [convert_fn(x) for x in raw] if convert_fn else raw
    if isinstance(raw, str):
        try:
            parsed = json.loads(raw)
            return [convert_fn(x) for x in parsed] if convert_fn else parsed
        except (json.JSONDecodeError, ValueError):
            return [x.strip() for x in raw.split(",") if x.strip()]
    return []


def _is_5m_btc_market(question: str, slug: str) -> bool:
    """
    Detect 5-minute BTC markets.
    Real patterns from the API:
      question: "Bitcoin Up or Down - February 13, 10:50PM-10:55PM ET"
      slug: "btc-updown-5m-1771041000"
    """
    q = question.lower()
    s = slug.lower()

    # Primary: slug-based detection (most reliable)
    # Match "5m" but not "15m", "25m", etc.
    if "btc" in s and ("-5m-" in s or s.endswith("-5m") or "updown-5m" in s):
        return True

    # Secondary: question-based detection
    is_btc = "bitcoin" in q or "btc" in q
    is_directional = "up" in q or "down" in q or "above" in q or "below" in q

    # Check for 5-min time window patterns in the question
    has_5m_pattern = (
        "5 min" in q
        or "5-min" in q
        or "five min" in q
    )

    # Also detect by looking for 5-minute time windows like "10:50PM-10:55PM"
    # These have exactly 5-minute gaps
    if is_btc and is_directional and not has_5m_pattern:
        import re
        time_match = re.search(r"(\d{1,2}):(\d{2})\s*[AP]M\s*-\s*(\d{1,2}):(\d{2})\s*[AP]M", q, re.IGNORECASE)
        if time_match:
            h1, m1, h2, m2 = int(time_match.group(1)), int(time_match.group(2)), int(time_match.group(3)), int(time_match.group(4))
            diff = (h2 * 60 + m2) - (h1 * 60 + m1)
            if diff == 5 or diff == -55:  # handle hour wrap
                has_5m_pattern = True

    return is_btc and is_directional and has_5m_pattern


def _build_market_entry(m: dict) -> dict:
    """Extract relevant fields from a raw Gamma API market object."""
    return {
        "id": m.get("id"),
        "question": m.get("question"),
        "slug": m.get("slug"),
        "condition_id": m.get("conditionId"),
        "token_ids": _parse_json_field(m.get("clobTokenIds")),
        "outcomes": _parse_json_field(m.get("outcomes")),
        "outcome_prices": _parse_json_field(m.get("outcomePrices"), float),
        "end_date": m.get("endDate"),
        "neg_risk": any(
            e.get("negRisk", False) for e in (m.get("events") or [])
        ),
        "tick_size": m.get("orderPriceMinTickSize"),
    }


def find_active_5m_btc_markets() -> list[dict]:
    """
    Search Gamma API for active 5-minute Bitcoin markets.
    Only fetches the newest markets (1 page) to stay fast.
    """
    markets = []

    try:
        resp = requests.get(
            f"{GAMMA_API_HOST}/markets",
            params={
                "closed": "false",
                "active": "true",
                "limit": 20,
                "order": "createdAt",
                "ascending": "false",
            },
            timeout=15,
        )
        resp.raise_for_status()
        batch = resp.json()

        for m in batch:
            question = m.get("question") or ""
            slug = m.get("slug") or ""

            if _is_5m_btc_market(question, slug) and m.get("acceptingOrders"):
                entry = _build_market_entry(m)
                if len(entry["token_ids"]) >= 2 and len(entry["outcomes"]) >= 2:
                    markets.append(entry)

    except Exception as e:
        logger.error(f"Error scanning markets: {e}")

    logger.info(f"Found {len(markets)} active 5M BTC markets")
    return markets
