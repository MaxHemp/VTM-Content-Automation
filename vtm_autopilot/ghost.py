"""Ghost Admin-API-Client mit JWT-Auth (HS256, Key-Format id:secret)."""

import logging
import time

import jwt
import requests

from . import config

log = logging.getLogger(__name__)

TOKEN_TTL_SECONDS = 5 * 60


class GhostError(Exception):
    """Fehler bei der Kommunikation mit der Ghost Admin API."""


def make_token(admin_api_key: str | None = None) -> str:
    """Erzeugt ein kurzlebiges JWT aus dem Admin-API-Key (Format id:secret)."""
    key = admin_api_key or config.GHOST_ADMIN_API_KEY
    if not key or ":" not in key:
        raise GhostError("GHOST_ADMIN_API_KEY fehlt oder hat nicht das Format id:secret")
    key_id, secret = key.split(":", 1)
    iat = int(time.time())
    return jwt.encode(
        {"iat": iat, "exp": iat + TOKEN_TTL_SECONDS, "aud": "/admin/"},
        bytes.fromhex(secret),
        algorithm="HS256",
        headers={"alg": "HS256", "typ": "JWT", "kid": key_id},
    )


def _headers() -> dict:
    return {
        "Authorization": f"Ghost {make_token()}",
        "Accept-Version": "v5.0",
    }


def get_recent_posts(limit: int = 30) -> list[dict]:
    """Lädt die letzten Posts (Titel + URL) für Dubletten-Check und interne Verlinkung."""
    url = (
        f"{config.GHOST_API_URL}/ghost/api/admin/posts/"
        f"?limit={limit}&fields=title,url&order=published_at%20desc"
    )
    resp = requests.get(url, headers=_headers(), timeout=30)
    if resp.status_code != 200:
        raise GhostError(f"Ghost GET posts fehlgeschlagen ({resp.status_code}): {resp.text[:300]}")
    posts = resp.json().get("posts", [])
    return [{"title": p.get("title", ""), "url": p.get("url", "")} for p in posts]


def create_draft(title: str, html: str, excerpt: str, tags: list[str]) -> dict:
    """Legt einen Draft an. Rückgabe: {"id": ..., "edit_url": ...}."""
    url = f"{config.GHOST_API_URL}/ghost/api/admin/posts/?source=html"
    body = {
        "posts": [
            {
                "title": title,
                "html": html,
                "status": "draft",
                "custom_excerpt": excerpt,
                "tags": [{"name": t} for t in tags],
            }
        ]
    }
    resp = requests.post(url, json=body, headers=_headers(), timeout=60)
    if resp.status_code not in (200, 201):
        raise GhostError(f"Ghost POST draft fehlgeschlagen ({resp.status_code}): {resp.text[:300]}")
    data = resp.json()
    try:
        post_id = data["posts"][0]["id"]
    except (KeyError, IndexError) as exc:
        raise GhostError(f"Unerwartete Ghost-Antwort: {str(data)[:300]}") from exc
    edit_url = f"{config.GHOST_API_URL}/ghost/#/editor/post/{post_id}"
    log.info("Ghost-Draft angelegt: %s", edit_url)
    return {"id": post_id, "edit_url": edit_url}
