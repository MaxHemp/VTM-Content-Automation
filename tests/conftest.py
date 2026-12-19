import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))


@pytest.fixture
def mixed_content_blocks():
    """Anthropic-Antwort mit Tool-Use-, Search-Result- und mehreren Text-Blöcken."""
    return [
        {"type": "text", "text": "Ich starte jetzt die Recherche."},
        {"type": "server_tool_use", "id": "srvtoolu_1", "name": "web_search",
         "input": {"query": "insurtech dach news"}},
        {"type": "web_search_tool_result", "tool_use_id": "srvtoolu_1", "content": []},
        {"type": "text", "text": "Zwischenstand: Thema gewählt."},
        {"type": "server_tool_use", "id": "srvtoolu_2", "name": "web_search",
         "input": {"query": "guidewire migration allianz"}},
        {"type": "web_search_tool_result", "tool_use_id": "srvtoolu_2", "content": []},
        {"type": "text", "text": VALID_PACKAGE_JSON},
    ]


VALID_PACKAGE_JSON = """{
  "themenwahl_begruendung": "Hohe Relevanz für alle drei Personas.",
  "title": "Allianz migriert Bestandssystem auf S/4HANA in 18 Monaten",
  "html": "<p>Der Artikel.</p><h2>Eine Aussage.</h2><p>Mehr Text.</p>",
  "excerpt": "Die Allianz zeigt, wie eine Kernsystem-Migration im Zeitplan bleibt.",
  "focus_keyword": "Kernsystem-Migration",
  "tags": ["Kernsysteme & Modernisierung", "Cloud, Architektur & Infrastruktur"],
  "sources": [{"titel": "Pressemitteilung", "url": "https://example.com/pm", "datum": "2026-07-11"}],
  "linkedin_post": "Migration ist kein Projekt. Migration ist Betriebsmodell.",
  "newsletter_absatz": "Die Allianz hat angekündigt, ihr Bestandssystem zu migrieren.",
  "verworfene_kandidaten": [{"thema": "InsurTech-Funding setzt tragfähige Geschäftsmodelle voraus", "begruendung": "Zu dünn.", "score": 7, "quelle_url": "https://example.com/f"}],
  "review_notizen": "Lead geschärft, Haltung konkretisiert."
}"""


@pytest.fixture(autouse=True)
def block_live_network(monkeypatch):
    """No test may connect to an external API, mail server or webhook."""
    import socket

    def blocked(*args, **kwargs):
        pytest.fail("Live network forbidden in tests")

    monkeypatch.setattr(socket.socket, "connect", blocked)
    monkeypatch.setattr(socket.socket, "connect_ex", blocked)
    monkeypatch.setattr(socket, "getaddrinfo", blocked)
