"""Ghost Admin-API-Client mit JWT-Auth (HS256, Key-Format id:secret)."""

import logging
import time
from urllib.parse import urlparse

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


def image_url(value):
    return isinstance(value, str) and urlparse(value).scheme == "https" and bool(urlparse(value).hostname)


def upload_image(asset: dict) -> str:
    url = f"{config.GHOST_API_URL}/ghost/api/admin/images/upload/"
    resp = requests.post(url, headers=_headers(), files={"file": (asset["name"], asset["bytes"], asset["mime"])},
                         data={"purpose": "image", "ref": asset["sha256"]}, timeout=60, allow_redirects=False)
    if resp.status_code not in (200, 201):
        raise GhostError("Ghost image upload failed")
    try:
        value = resp.json()["images"][0]["url"]
    except (KeyError, IndexError, TypeError, ValueError) as exc:
        raise GhostError("Invalid image upload response") from exc
    if not image_url(value):
        raise GhostError("Missing confirmed HTTPS image URL")
    return value


def create_draft(title: str, html: str, excerpt: str, tags: list[str], *,
                 feature_image: str, feature_image_alt: str, feature_image_caption: str) -> dict:
    """Legt einen Draft an. Rückgabe: {"id": ..., "edit_url": ...}."""
    if not image_url(feature_image) or not feature_image_alt.strip() or not feature_image_caption.strip():
        raise GhostError("A confirmed cover with alt text and caption is required")
    url = f"{config.GHOST_API_URL}/ghost/api/admin/posts/?source=html"
    body = {
        "posts": [
            {
                "title": title,
                "html": html,
                "status": "draft",
                "feature_image": feature_image,
                "feature_image_alt": feature_image_alt,
                "feature_image_caption": feature_image_caption,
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
        post = data["posts"][0]
        post_id = post["id"]
        if post.get("status") != "draft" or post.get("feature_image") != feature_image:
            raise GhostError("Draft or cover not confirmed by Ghost")
    except (KeyError, IndexError) as exc:
        raise GhostError(f"Unerwartete Ghost-Antwort: {str(data)[:300]}") from exc
    edit_url = f"{config.GHOST_API_URL}/ghost/#/editor/post/{post_id}"
    log.info("Ghost-Draft angelegt: %s", edit_url)
    return {"id": post_id, "edit_url": edit_url}
