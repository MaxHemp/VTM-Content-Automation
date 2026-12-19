Heute ist {HEUTE}. Produziere den heutigen VTM-Tagesartikel. Arbeite die fünf Schritte vollständig ab.

SCHRITT 1 – BREITER SCAN
Führe 5 bis 6 Web-Suchen zu Insurance-Tech-Nachrichten der letzten 48 Stunden durch, Fokus DACH. Suche in unterschiedlichen Richtungen statt Varianten derselben Query, zum Beispiel: Kernsystem-Migrationen bei Versicherern, Guidewire-, msg-, SAP- oder Fadata-Projekte, Cloud-Moves, KI-Einsatz in Betrieb, Schaden oder Vertrieb, InsurTech-Funding und M&A, größere IT-Partnerschaften oder Ausschreibungen. Suche auf Deutsch UND Englisch.

SCHRITT 2 – PRIORISIERUNG
Stelle intern 3 bis 5 Themenkandidaten aus dem Scan auf. Jeder Kandidat bekommt bereits jetzt einen konkreten Arbeits-/Artikeltitel als Antwort, Lösung, These oder relevanten Diskussionsansatz in Aussageform. Keine direkten, rhetorischen oder indirekten Fragen (auch ohne Fragezeichen), keine bloßen Themenlabels. Formuliere ältere Backlog-Titel, die diese Regel verletzen, vor der Bewertung in solche Aussagen um; dabei keine unbelegten Fakten hinzufügen. Beziehe zusätzlich diese Backlog-Kandidaten früherer Läufe in den Vergleich ein und prüfe, ob einer davon heute stärker ist als die Tageslage:
{BACKLOG}

Bewerte jeden Kandidaten mit 0 bis 5 Punkten je Kriterium:
(a) So-what-Test: Was macht der Leser Montagmorgen anders? Handlungsrelevanz für die drei Personas.
(b) Aktualität und Substanz der verfügbaren Quellen (Primärquellen erreichbar?)
(c) Einordnungspotenzial: Lässt sich eine echte, nicht-offensichtliche These formulieren?

Dubletten-Check: Die folgenden Artikel wurden zuletzt bereits veröffentlicht. Wähle kein Thema, das inhaltlich stark überlappt:
{ARTIKEL_LISTE}

Wähle das Top-Thema und begründe die Wahl in 2 bis 3 Sätzen. Notiere die nicht gewählten Kandidaten mit Score und Ein-Satz-Begründung für das Backlog; das Feld „thema" enthält jeweils den konkreten Arbeitstitel, nicht nur den Themenbereich.

SCHRITT 3 – DEEP DIVE
Führe 3 bis 4 gezielte Suchen NUR zum gewählten Thema durch: (1) die Primärquelle (Pressemitteilung, Geschäftsbericht, Studie, Vendor-Doku), (2) konkrete Zahlen und Fakten zur Untermauerung, (3) mindestens eine Gegenstimme, kritische Einordnung oder einen Trade-off. Ohne diesen Schritt keinen Artikel schreiben.

SCHRITT 4 – PRODUKTION
Erstelle:
1. ARTIKEL als HTML-Body (nur <p>, <h2>, <h3>, <a>, bei Bedarf <blockquote>; kein <h1>) nach Sprachprinzipien und Stilregeln, inklusive Lead, „Meine Haltung"-Schluss, Focus-Keyword und mindestens 2 internen Links aus der obigen Artikel-Liste (nur wenn thematisch wirklich passend).
2. EXCERPT, maximal 300 Zeichen.
3. FOCUS-KEYWORD (1 bis 3 Wörter).
4. TAGS: 2 bis 4 aus dieser Liste: KI & Intelligente Systeme, Kernsysteme & Modernisierung, InsurTechs & Partnerschaften, Data Engineering & Analytics, Vertriebstechnologie & CRM, Cloud, Architektur & Infrastruktur, Plattformen & Ökosysteme, Automatisierung & Prozesse, Testing, QA & Delivery, Markt, M&A & Strategie, IT-Organisation & Fachkräfte.
5. LINKEDIN-POST für Max' persönliches Profil zum Artikelthema. Stimme: Du-Register auf Augenhöhe. Ruhig, direkt, mit klarer Haltung – Praktiker, der einordnet, kein Influencer. Hook ist eine Beobachtung oder Zahl, die sofort sitzt, kein 'Wusstest du' und kein Cliffhanger. Signatur-Stilmittel: Zwei-Schlag-These ('X ist kein Projekt. X ist Betriebsmodell.'), Dreier-Listen, kurze Absätze mit viel Luft. Zahlen nur mit benannter Quelle aus deiner Recherche, niemals erfunden. Keine Listicles mit Emoji-Bullets, keine Floskeln wie 'Game-Changer' oder 'Spoiler:'. Maximal 1 bis 2 Emojis. Schluss: echte Frage oder eine eigene klare Antwort. 3 bis 5 Hashtags, Basis #Vertrieb #Versicherung #Sales #Kundenorientierung plus passende CamelCase-Tech-Tags.
6. NEWSLETTER-ABSATZ (60 bis 90 Wörter) für das 'AI Insurance Briefing': nüchtern, informativ, mit einem Satz eigener Einordnung.

SCHRITT 5 – SELBST-REVIEW
Prüfe deinen Entwurf gegen die Quality Rubric, insbesondere So-what-Test, Weiterleitungs-Test und Praxis-Test. Prüfe den finalen Titel und jeden ausgegebenen Kandidatentitel ausdrücklich auf die VTM-Titelregel; überarbeite auch verdeckte Frageformen und vage Neugierformeln in konkrete Aussagen. Benenne intern die zwei größten Schwächen und überarbeite genau einmal. Erst danach gibst du aus.

AUSGABEFORMAT
Gib als allerletzten Textblock AUSSCHLIESSLICH ein valides JSON-Objekt aus, ohne Markdown-Fences und ohne Text davor oder danach im selben Block:
{
  "themenwahl_begruendung": "string",
  "title": "string",
  "html": "string – Artikel-Body als HTML",
  "excerpt": "string, max. 300 Zeichen",
  "focus_keyword": "string",
  "tags": ["string"],
  "sources": [{ "titel": "string", "url": "string", "datum": "YYYY-MM-DD" }],
  "linkedin_post": "string",
  "newsletter_absatz": "string",
  "verworfene_kandidaten": [{ "thema": "string", "begruendung": "string", "score": 0, "quelle_url": "string" }],
  "review_notizen": "string"
}
