# vtm-autopilot

Erzeugt täglich autonom einen Fachartikel für das VersicherungsTech Magazin (Ghost CMS) — immer als **Draft**, nie als Publish. Ersetzt den bisherigen n8n-Workflow.

## Ablauf eines Laufs

1. Letzte 30 Artikel aus Ghost laden (Dubletten-Check + interne Verlinkung)
2. Themen-Backlog laden (`backlog.json`, verworfene Kandidaten der letzten 14 Tage)
3. Ein agentischer Call an die Anthropic Messages API mit Web Search: breiter Scan → Priorisierung → Deep Dive → Artikel + Paket → Selbst-Review → JSON
4. JSON extrahieren und validieren; verbindliche Titelregel vom 17.12.2026 für Artikel und alle Themenkandidaten (siehe [Titelprüfung](docs/title-policy-2026-12-17.md))
5. Technische Titelprüfung vor dem Chefredakteur-Gate (zweiter Call, frischer Kontext einschließlich Kandidatentitel): APPROVED oder REJECTED mit max. 3 Hinweisen. Bei REJECTED genau eine Korrekturschleife, danach erneute Gate-Prüfung; nur gültiges APPROVED erlaubt einen Draft
6. Asset-Gate: freigegebene Titelbild-/LinkedIn-/Newsletter-Assets prüfen und Ghost-Upload bestätigen; erst dann Ghost-Draft mit Feature Image anlegen
7. Backlog aktualisieren
8. Morgen-Briefing per Mail und/oder Webhook (LinkedIn-Post, Newsletter-Absatz, Quellen, Gate-Ergebnis, Edit-URL)
9. Bei jedem Fehler: Fehler-Benachrichtigung, Exit-Code ≠ 0

## CLI

```bash
python -m vtm_autopilot run              # voller Lauf
python -m vtm_autopilot run --dry-run    # alles echt, aber ohne Ghost/Backlog/State/Versand; Paket auf stdout
python -m vtm_autopilot run --force      # Tageslock ignorieren (kein offener Lauf darf übersprungen werden)
python -m vtm_autopilot retry-delivery   # ausstehenden Versand ohne LLM oder Ghost-POST wiederholen
```

Ein zweiter erfolgreicher Lauf am selben Tag wird übersprungen, außer mit `--force`. Offene Läufe werden vor jeder neuen Generierung fortgesetzt; auch `--force` umgeht dies nicht.

## Wiederanlauf und Betriebsgrenzen

- `state.json` speichert das genehmigte Paket, Ghost-ID, Backlog-Status und Versandstatus je Kanal atomar. Erst nach allen Kanälen wird der ursprüngliche Lauftag als erfolgreich markiert. Datei und Lock auf dauerhaftem, lokalem Linux-Dateisystem halten, nicht ins Repository übernehmen oder bei Deployment löschen. Ein Host pro Workflow; für mehrere Hosts wird eine verteilte Sperre benötigt.
- Bei Versandfehler: `python -m vtm_autopilot retry-delivery`. Erfolgreich gespeicherte Kanäle bleiben übersprungen. Ein ausstehendes Backlog-Update wird bei Bedarf nachgeholt. Kein Ghost-POST oder LLM-Aufruf im Retry. SMTP/HTTP-Erfolg bestätigt Annahme durch den Transport, nicht Inbox-Zustellung; Timeout nach Annahme kann bei Wiederholung eine doppelte Benachrichtigung ergeben.
- Bei Ghost-Timeout oder Crash nach POST-Intent ohne gespeicherte ID: kein automatischer erneuter POST. Operator muss Ghost prüfen. Nach eindeutiger Identifikation und gesichertem Backup bei gestopptem Prozess `pending.draft` mit bestätigter ID und Edit-URL ergänzen. Nur bei sicher nachgewiesenem Nichtanlegen `pending.draft_started` auf false setzen; danach normaler run. Bei Versandstatus sending erst tatsächlichen Versand prüfen, dann manuell auf sent oder failed setzen. Niemals den Zustand blind löschen.
- Alte state.json mit last_success bleibt lesbar, beweist jedoch wegen des früheren Fehlers keine Zustellung. Vor Migration ggf. alte Entwürfe und Versandstatus abgleichen. Ungültige Zustandsdateien blockieren neue Läufe.
- Kanäle und Zielkonfiguration während eines offenen Laufs nicht ändern. Dry-run macht echte Ghost-Lesezugriffe und kostenpflichtige LLM-Aufrufe; für kostenfreie Tests pytest mit Mocks verwenden. Revision kann einen weiteren Gate-Call benötigen. Keine Aktivierung oder Live-Tests ohne Freigabe.
- Wiederverwendung: state.py und delivery.py als Muster für Briefing/Shortlist nutzen, mit getrennten Zustandsdateien, Scheduler und workflow-spezifischem Ausgabeadapter; Ghost und Backlog sind noch artikelspezifisch.

## Unabhängiger Watchdog (noch nicht aktiviert)

`python -m vtm_autopilot.watchdog --state state.json` liest ausschließlich Statusdaten und gibt JSON sowie Exit-Code 0 (healthy/running) oder 1 (Alarm) aus. Kein Ghost, kein LLM, keine E-Mail. Ein eigener systemd-Timer prüft alle zehn Minuten, unabhängig vom Artikel-Timer. Nach 06:45 Berlin ist der heutige Lauf fällig; zuvor gilt der letzte fällige Tag. Der Artikelprozess speichert vor dem ersten externen Aufruf einen Startmarker. Fehlende Starts, überfällige Starts, gescheiterte Versuche, offene Zustellungen und korrupte/alte unbestätigte Zustände werden erkannt. Für andere Workflows separate Zustandsdateien sowie --scheduled, --weekdays (0=Montag) und --grace-minutes setzen.

Bei Alarm: `journalctl -u vtm-watchdog.service` und `journalctl -u vtm-autopilot.service` prüfen; bei bestätigtem Ghost-Draft und Versandfehler retry-delivery benutzen. Kein automatischer Neustart oder Versand durch den Watchdog. Vor Aktivierung alte Erfolgsmarker abgleichen und die Frist mit dem tatsächlichen Produktionszeitplan abstimmen. Der Watchdog meldet lokal über systemd, nicht direkt an den Geschäftsführer. Für Host-Ausfall und Alarmzustellung an Jürgen ist ein externer Heartbeat/Alarmkanal nötig; erst nach Freigabe verbinden. Beide neuen Units sind Vorlagen, nicht installiert.

## Visual System und Asset-Gate

Siehe [Editorial Asset Contract](docs/editorial-assets.md). Ohne lokal geprüfte und freigegebene Assets bleibt das Artikelpaket im Checkpoint; kein Ghost-Entwurf und kein Erfolgsstatus. Der Offline-Renderer erzeugt reproduzierbare Kandidaten aus freigegebenen Original-Mastern, Schriftdateien und thematischen Motiven. Siehe Vertrag für den CLI-Aufruf. Original-Master-Kalibrierung, Motivbeschaffung und unabhängige visuelle Freigabe sind noch nicht angebunden. Nicht aktivieren ohne Freigabe.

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
