# vtm-autopilot

Erzeugt täglich autonom einen Fachartikel für das VersicherungsTech Magazin (Ghost CMS) — immer als **Draft**, nie als Publish. Ersetzt den bisherigen n8n-Workflow.

## Ablauf eines Laufs

1. Letzte 30 Artikel aus Ghost laden (Dubletten-Check + interne Verlinkung)
2. Themen-Backlog laden (`backlog.json`, verworfene Kandidaten der letzten 14 Tage)
3. Ein agentischer Call an die Anthropic Messages API mit Web Search: breiter Scan → Priorisierung → Deep Dive → Artikel + Paket → Selbst-Review → JSON
4. JSON extrahieren und validieren
5. Chefredakteur-Gate (zweiter Call, frischer Kontext): APPROVED oder REJECTED mit max. 3 Hinweisen. Bei REJECTED genau eine Korrekturschleife, danach geht es in jedem Fall weiter
6. Ghost-Draft anlegen
7. Backlog aktualisieren
8. Morgen-Briefing per Mail und/oder Webhook (LinkedIn-Post, Newsletter-Absatz, Quellen, Gate-Ergebnis, Edit-URL)
9. Bei jedem Fehler: Fehler-Benachrichtigung, Exit-Code ≠ 0

## CLI

```bash
python -m vtm_autopilot run              # voller Lauf
python -m vtm_autopilot run --dry-run    # alles echt, aber ohne Ghost/Backlog/State/Versand; Paket auf stdout
python -m vtm_autopilot run --force      # Tageslock ignorieren
```

Ein zweiter Lauf am selben Tag wird übersprungen (Tageslock in `state.json`), außer mit `--force`.

## Feedback-Loop

Redaktionelle Lektionen in `lessons.md` eintragen (eine pro Zeile, außerhalb des Kommentarblocks). Sie werden dem System-Prompt bei jedem Lauf automatisch angehängt.

## Deployment auf Hetzner (max. 10 Schritte)

Voraussetzung: Ubuntu/Debian-Server mit Python 3.11+.

1. Server-Zeitzone auf Europe/Berlin stellen (wichtig für Timer und Tageslock): `timedatectl set-timezone Europe/Berlin`
2. Nutzer anlegen und Code ausrollen: `useradd -r -m vtm && git clone <repo> /opt/vtm-autopilot && chown -R vtm:vtm /opt/vtm-autopilot`
3. Virtualenv einrichten: `cd /opt/vtm-autopilot && python3 -m venv venv && venv/bin/pip install -r requirements.txt`
4. Konfiguration: `cp .env.example .env`, dann `.env` befüllen (Anthropic-Key, Ghost-Admin-Key `id:secret`, SMTP oder Webhook) und absichern: `chmod 600 .env && chown vtm:vtm .env`
5. Testlauf ohne Nebenwirkungen: `sudo -u vtm venv/bin/python -m vtm_autopilot run --dry-run`
6. systemd-Units installieren: `cp deploy/vtm-autopilot.service deploy/vtm-autopilot.timer /etc/systemd/system/ && systemctl daemon-reload`
7. Timer aktivieren (täglich 06:00, holt verpasste Läufe nach): `systemctl enable --now vtm-autopilot.timer`
8. Einmal manuell scharf laufen lassen: `systemctl start vtm-autopilot.service`
9. Log kontrollieren: `journalctl -u vtm-autopilot.service -e` und `tail -f /opt/vtm-autopilot/logs/autopilot.log`
10. Nächste Ausführung prüfen: `systemctl list-timers vtm-autopilot.timer`

## Entwicklung

```bash
pip install -r requirements-dev.txt
python -m pytest tests/ -q
```

Tests laufen komplett ohne Live-API (alles gemockt).
