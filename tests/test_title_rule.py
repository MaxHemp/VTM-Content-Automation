"""Offline title rule: executable with stdlib unittest or pytest; all titles fictitious."""
import copy
import unittest

from vtm_autopilot import parser


# None from title_rule_violation means only "no detectable question", not editorial approval.
TITLE_CASES = [
    # Explicit, rhetorical and punctuation-obfuscated questions.
    ("Kann KI den Schadenprozess beschleunigen?", True),
    ("KI im Bestand: Lohnt sich die Migration?", True),
    ("Wird die Cloud zum Standard bei Versicherern?", True),
    ("KI ohne Kontrolle: Wer trägt die Verantwortung?", True),
    ("KI im Schaden？", True),
    ("Neue APIs für Makler&quest;", True),
    ("Neue Plattformen für den Vertrieb⁇", True),
    ("Automatisierung im Bestand: Fortschritt‽", True),
    # Question forms with no question mark, including indirect/open questions.
    ("Wie Versicherer ihre Altsysteme modernisieren", True),
    ("Warum KI-Agenten den Kundenservice verändern", True),
    ("Welche Modelle für Underwriter geeignet sind", True),
    ("Ob KI im Schaden wirklich Zeit spart", True),
    ("Versicherer und die Frage, ob KI im Bestand skaliert", True),
    ("Noch offen, wann Versicherer ihre Kernsysteme ablösen", True),
    ("Unklar ist, wie Makler ihre Schnittstellen absichern", True),
    ("Versicherer fragen sich, ob KI Fehler reduziert", True),
    ("KI im Schaden: Was sich jetzt ändert", True),
    ("Cloud-Migration – Wie der Umstieg gelingen kann", True),
    ("Reicht die Datenqualität für KI im Schaden", True),
    ("Kann KI Bestandsdaten zuverlässig korrigieren", True),
    ("KI im Schaden: Fluch oder Segen", True),
    ("KI im Vertrieb: Chance oder Risiko", True),
    ("W\u200bie Versicherer IT-Projekte beschleunigen", True),
    ("„Woran die Cloud-Migration scheitert“", True),
    ("Die Plattform ist live. Wie geht es weiter", True),
    # Concrete answers, solutions, theses, debate angles.
    ("Klare Freigabegrenzen machen KI im Schaden beherrschbar", False),
    ("APIs verkürzen die Datenerfassung bei Maklern", False),
    ("Cloud-Migrationen brauchen einen belastbaren Rückfallplan", False),
    ("Ohne saubere Bestandsdaten bleibt KI ein teures Experiment", False),
    ("Verbindliche Rollen begrenzen Risiken autonomer Agenten", False),
    ("InsurTech-Funding setzt tragfähige Geschäftsmodelle voraus", False),
    ("Versicherer sollten Legacy-Systeme schrittweise ablösen", False),
    ("KI im Schaden: Menschliche Freigaben begrenzen das Risiko", False),
    ("Der nächste Cloud-Schritt beginnt bei den Betriebskosten", False),
    ("KI braucht klare Daten ebenso wie klare Zuständigkeiten", False),
    ("Obwohl der Pilot läuft, fehlt die Freigabe für den Betrieb", False),
    ("Weniger Testaufwand durch automatisierte Regressionstests", False),
    ("So begrenzen Freigabeschwellen Fehler im Schadenprozess", False),
    ("Eine These für IT-Teams: APIs statt weiterer Schattenprozesse", False),
    ("Ein Audit als Grundlage für eine bessere Datenqualität", False),
    ("Wichtige Freigaben verbleiben beim Schadenexperten", False),
    ("Versicherer setzen auf APIs statt manueller Datenerfassung", False),
]


def package():
    return {
        "title": "KI braucht klare Freigabegrenzen",
        "html": "<p>Was ist eine Freigabe? Eine Kontrolle.</p>",
        "excerpt": "Ein Beispiel.",
        "tags": ["KI"],
        "sources": [{"titel": "Wie werden Daten geprüft?", "url": "https://example.com"}],
        "linkedin_post": "Was denken Sie?",
        "newsletter_absatz": "Ein Beispiel.",
        "themenwahl_begruendung": "Ein Beispiel.",
        "focus_keyword": "KI",
        "verworfene_kandidaten": [{"thema": "APIs senken den Erfassungsaufwand"}],
    }


class TitleRuleTests(unittest.TestCase):
    def test_title_matrix_in_both_roles(self):
        for headline, should_block in TITLE_CASES:
            for field in ("title", "thema"):
                with self.subTest(headline=headline, field=field):
                    data = package()
                    if field == "title":
                        data["title"] = headline
                    else:
                        data["verworfene_kandidaten"][0]["thema"] = headline
                    if should_block:
                        with self.assertRaises(parser.TitleRuleError):
                            parser.validate_package(data)
                    else:
                        self.assertEqual(parser.validate_package(data), data)

    def test_rejection_does_not_rewrite_title_or_candidate(self):
        data = package()
        data["title"] = "KI im Schaden?"
        data["verworfene_kandidaten"][0]["thema"] = "Wie KI Akten prüft"
        before = copy.deepcopy(data)
        with self.assertRaises(parser.TitleRuleError) as found:
            parser.validate_titles(data)
        self.assertEqual(data, before)
        self.assertEqual(len(found.exception.hints), 2)
        self.assertIn("TITEL", found.exception.hints[0])
        self.assertIn("THEMENVORSCHLÄGE 1", found.exception.hints[1])

    def test_unrelated_question_marks_allowed(self):
        self.assertEqual(parser.validate_package(package())["title"],
                         "KI braucht klare Freigabegrenzen")

    def test_reports_all_invalid_candidates_in_one_hint(self):
        data = package()
        data["verworfene_kandidaten"] += [
            {"thema": "Warum KI hilft"}, {"thema": "Ist KI sicher?"}, {"thema": "KI spart Zeit"}
        ]
        with self.assertRaises(parser.TitleRuleError) as found:
            parser.validate_titles(data)
        self.assertIn("2 (", found.exception.hints[0])
        self.assertIn("3 (", found.exception.hints[0])
        self.assertNotIn("4 (", found.exception.hints[0])

    def test_invalid_candidate_shapes_rejected(self):
        for candidates in (None, {}, [None], [{}], [{"thema": 7}], [{"thema": " "}]):
            with self.subTest(candidates=candidates), self.assertRaises(parser.TitleRuleError):
                data = package()
                data["verworfene_kandidaten"] = candidates
                parser.validate_package(data)

    def test_title_matrix_not_semantic_approval(self):
        # These deliberately empty claims are for semantic gate review, not regex approval.
        for title in ("Digitalisierung bei Versicherern", "KI verändert alles",
                      "Die Wahrheit über neue Technologien"):
            with self.subTest(title=title):
                self.assertIsNone(parser.title_rule_violation(title))


if __name__ == "__main__":
    unittest.main()
