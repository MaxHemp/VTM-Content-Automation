# VTM-Titelregel (17.12.2026) – Änderungsvorschlag

Jeder Artikeltitel und jeder Themenvorschlag/Arbeitstitel vermittelt eine konkrete Antwort, Lösung, These oder einen relevanten Diskussionsansatz als Aussage. Keine Frage, auch nicht ohne Fragezeichen. Keine bloßen Themenlabels. Fakten und Hypothesen bleiben getrennt.

## Umsetzung

- `system.md`: verbindliche redaktionelle Regel; `user.md`: auch intern bei der Themenpriorisierung und bei allen ausgegebenen Backlog-Kandidaten anwenden. Alte Backlog-Kandidaten beim erneuten Vorschlagen quellengetreu umformulieren. Bestehende Backlog-Dateien werden nicht migriert.
- `parser.py`: prüft Artikel- und Kandidatentitel deterministisch (Fragezeichen inklusive Unicode/HTML-Entitäten, W-/Ob-Frageformen am Anfang und nach Titeltrennern, häufige Verb-Erst- und indirekte/alternative Fragen). Gibt bei Verstoß konkrete Feldhinweise statt Titel eigenmächtig umzuschreiben. Die CI bleibt offline.
- `editor_gate.py` / `gate.md`: übergebene Kandidatentitel werden unabhängig mitgeprüft, insbesondere Aussagegehalt und Frageformen, die die Heuristik nicht erkennt.
- `__main__.py`: eine gemeinsame Korrekturschleife für technische oder semantische Ablehnung. Vor jeder Gate-Prüfung erneut die Titelregel prüfen. Nach zweiter Ablehnung kein neuer Ghost-Draft, kein neues Asset, kein neues Backlog, kein Erfolgsbriefing.
- `delivery.py`: Titelprüfung zusätzlich am neuen Checkpoint und vor der Auslieferung eines noch nicht angelegten Ghost-Entwurfs.
- Externe Quellentitel, Fragen im Artikeltext und LinkedIn-Text werden nicht umgeschrieben. Die bestehenden Regeln zu Länge, Stil, Quellen und Zwischenüberschriften bleiben erhalten.

Die Python-Heuristik ist absichtlich konservativ, aber kein Sprachmodell. Sie erkennt nicht alle grammatisch möglichen Fragen und kann legitime Satzteile mit Fragewort-/Verb-Erst-Einstieg zur Revision schicken. Eine technische Freigabe ist keine redaktionelle Freigabe. Beispiele, die der Parser bewusst nicht als Frage erkennt, die das redaktionelle Gate aber als zu vage ablehnen muss: „Digitalisierung bei Versicherern“, „KI verändert alles“, „Die Wahrheit über neue Technologien“.

## Tests und Status

```bash
python -m unittest -v tests.test_title_rule
python -m unittest -v tests.test_title_flow
python -m pytest tests/ -q
```

Die Titelmatrix umfasst 42 fiktive Titel: 25 erkennbare Fragen und 17 Aussagen. Jeder Titel wird je einmal als Artikel- und Kandidatentitel geprüft (84 Fälle). Die acht Orchestrierungs-/Gate-/Delivery-Tests prüfen die kontrollierte Revision, erneute Prüfung, Fallunterscheidung und Blockade vor Auslieferung. Die semantischen Gate-Entscheidungen in den Ablauftests sind simuliert, keine gemessenen LLM-Urteile.

Vor Aktivierung: vollständigen Offline-CI-Lauf mit installierten Dependencies durchführen, den tatsächlich eingesetzten Workflow und seinen Commit verifizieren (die GitHub Actions sind nur Tests), offene Checkpoints mit Ghost abgleichen und bestehende Entwürfe nicht ungeprüft ändern oder erneut anlegen. Bereits angelegte Drafts werden durch die Titelprüfung beim Resume nicht nachträglich umgeschrieben. Für den produktiven Wechsel muss der Operator offene Alt-Pakete vorab separat redaktionell beurteilen. Zwei Testpakete einschließlich Themenvorschlägen redaktionell abnehmen. Kein kostenpflichtiger Lauf, keine Aktivierung oder Veröffentlichung ohne ausdrückliche Freigabe.
