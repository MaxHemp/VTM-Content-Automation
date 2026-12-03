import time
from unittest.mock import MagicMock, patch

import jwt
import pytest

from vtm_autopilot import config, ghost

SECRET_HEX = "aa" * 32
API_KEY = f"6543210fedcba9876543210f:{SECRET_HEX}"


class TestMakeToken:
    def test_header_and_payload(self):
        token = ghost.make_token(API_KEY)
        header = jwt.get_unverified_header(token)
        assert header["alg"] == "HS256"
        assert header["typ"] == "JWT"
        assert header["kid"] == "6543210fedcba9876543210f"

        payload = jwt.decode(
            token, bytes.fromhex(SECRET_HEX), algorithms=["HS256"], audience="/admin/"
        )
        assert payload["aud"] == "/admin/"

    def test_exp_window_is_five_minutes(self):
        now = int(time.time())
        token = ghost.make_token(API_KEY)
        payload = jwt.decode(
            token, bytes.fromhex(SECRET_HEX), algorithms=["HS256"], audience="/admin/"
        )
        assert abs(payload["iat"] - now) <= 2
        assert payload["exp"] - payload["iat"] == 300

    def test_invalid_key_format_raises(self):
        with pytest.raises(ghost.GhostError):
            ghost.make_token("kein-doppelpunkt")

    def test_missing_key_raises(self):
        with pytest.raises(ghost.GhostError):
            ghost.make_token("")


@pytest.fixture
def ghost_env(monkeypatch):
    monkeypatch.setattr(config, "GHOST_ADMIN_API_KEY", API_KEY)
    monkeypatch.setattr(config, "GHOST_API_URL", "https://vtm.example")


class TestGetRecentPosts:
    def test_request_and_mapping(self, ghost_env):
        mock_resp = MagicMock(status_code=200)
        mock_resp.json.return_value = {
            "posts": [{"title": "A", "url": "https://vtm.example/a", "extra": 1}]
        }
        with patch("vtm_autopilot.ghost.requests.get", return_value=mock_resp) as mock_get:
            posts = ghost.get_recent_posts(limit=30)

        assert posts == [{"title": "A", "url": "https://vtm.example/a"}]
        url = mock_get.call_args.args[0]
        assert url.startswith("https://vtm.example/ghost/api/admin/posts/")
        assert "limit=30" in url and "fields=title,url" in url
        headers = mock_get.call_args.kwargs["headers"]
        assert headers["Authorization"].startswith("Ghost ")
        assert headers["Accept-Version"] == "v5.0"

    def test_error_status_raises(self, ghost_env):
        mock_resp = MagicMock(status_code=401, text="unauthorized")
        with patch("vtm_autopilot.ghost.requests.get", return_value=mock_resp):
            with pytest.raises(ghost.GhostError):
                ghost.get_recent_posts()


class TestCreateDraft:
    def test_body_and_edit_url(self, ghost_env):
        mock_resp = MagicMock(status_code=201)
        mock_resp.json.return_value = {"posts": [{"id": "abc123", "status": "draft", "feature_image": "https://vtm.example/cover.png"}]}
        with patch("vtm_autopilot.ghost.requests.post", return_value=mock_resp) as mock_post:
            result = ghost.create_draft("Titel", "<p>x</p>", "Excerpt", ["Tag1", "Tag2"], feature_image="https://vtm.example/cover.png", feature_image_alt="Motiv", feature_image_caption="KI-generiert")

        assert result == {
            "id": "abc123",
            "edit_url": "https://vtm.example/ghost/#/editor/post/abc123",
        }
        url = mock_post.call_args.args[0]
        assert url.endswith("/ghost/api/admin/posts/?source=html")
        body = mock_post.call_args.kwargs["json"]
        post = body["posts"][0]
        assert post["status"] == "draft"
        assert post["feature_image"] == "https://vtm.example/cover.png"
        assert post["custom_excerpt"] == "Excerpt"
        assert post["tags"] == [{"name": "Tag1"}, {"name": "Tag2"}]

    def test_error_status_raises(self, ghost_env):
        mock_resp = MagicMock(status_code=422, text="validation error")
        with patch("vtm_autopilot.ghost.requests.post", return_value=mock_resp):
            with pytest.raises(ghost.GhostError):
                ghost.create_draft("T", "<p></p>", "E", [], feature_image="https://vtm.example/cover.png", feature_image_alt="Motiv", feature_image_caption="KI-generiert")


def test_missing_cover_blocks_post(ghost_env):
    with patch("vtm_autopilot.ghost.requests.post") as post:
        with pytest.raises(ghost.GhostError):
            ghost.create_draft("T", "<p>x</p>", "E", [], feature_image="", feature_image_alt="A", feature_image_caption="C")
        post.assert_not_called()


def test_upload_requires_confirmed_url(ghost_env):
    response = MagicMock(status_code=201)
    response.json.return_value = {"images": [{"url": "https://vtm.example/cover.png"}]}
    with patch("vtm_autopilot.ghost.requests.post", return_value=response) as post:
        assert ghost.upload_image({"name": "cover.png", "bytes": b"test", "mime": "image/png", "sha256": "x"}) == "https://vtm.example/cover.png"
        assert post.call_args.kwargs["files"]["file"][0] == "cover.png"
    response.json.return_value = {"images": []}
    with patch("vtm_autopilot.ghost.requests.post", return_value=response):
        with pytest.raises(ghost.GhostError):
            ghost.upload_image({"name": "cover.png", "bytes": b"test", "mime": "image/png", "sha256": "x"})
