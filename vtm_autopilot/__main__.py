"""CLI: python -m vtm_autopilot run [--dry-run] [--force]"""

import argparse
import logging
import sys
from logging.handlers import RotatingFileHandler

from . import backlog, briefing, config, editor_gate, generator, ghost, parser, state

log = logging.getLogger("vtm_autopilot")


def setup_logging() -> None:
    config.LOG_DIR.mkdir(parents=True, exist_ok=True)
    fmt = logging.Formatter("%(asctime)s %(levelname)s %(name)s: %(message)s")
    root = logging.getLogger()
    root.setLevel(logging.INFO)
    stream = logging.StreamHandler(sys.stdout)
    stream.setFormatter(fmt)
    root.addHandler(stream)
    file_handler = RotatingFileHandler(
        config.LOG_FILE, maxBytes=2_000_000, backupCount=5, encoding="utf-8"
    )
    file_handler.setFormatter(fmt)
    root.addHandler(file_handler)


def print_package(package: dict, gate_result: dict, revised: bool) -> None:
    """Dry-Run-Ausgabe: komplettes Paket formatiert auf stdout."""
    sep = "=" * 72
    print(sep)
    print("DRY-RUN — es wurde nichts nach Ghost geschrieben, versendet oder gespeichert")
    print(sep)
    print(briefing.build_briefing_text(package, gate_result, revised, draft=None))
    print(sep)
    print("ARTIKEL-HTML:")
    print(package.get("html", ""))
    print(sep)
    print(f"TAGS: {', '.join(package.get('tags') or [])}")
    kandidaten = package.get("verworfene_kandidaten") or []
    if kandidaten:
        print("VERWORFENE KANDIDATEN:")
        for k in kandidaten:
            print(f"  - {k.get('thema', '?')} (Score {k.get('score', '?')}): {k.get('begruendung', '')}")
    print(sep)


def run(dry_run: bool = False, force: bool = False) -> int:
    if not dry_run and not force and state.already_ran_today():
        log.info("Heute bereits erfolgreich gelaufen — überspringe (mit --force erzwingen)")
        return 0

    # 1. Kontext laden
    posts = ghost.get_recent_posts(limit=30)
    log.info("%d bestehende Artikel geladen", len(posts))
    backlog_entries = backlog.load()
    log.info("%d Backlog-Kandidaten geladen", len(backlog_entries))

    # 2. Haupt-Call
    system_prompt = generator.load_system_prompt()
    user_prompt = generator.build_user_prompt(posts, backlog.as_markdown(backlog_entries))
    response = generator.generate(user_prompt, system_prompt)
    package = parser.parse_response(response.content)
    log.info("Artikel generiert: %s", package["title"])

    # 3. Chefredakteur-Gate + maximal eine Korrekturschleife
    gate_result = editor_gate.review(package["title"], package["excerpt"], package["html"])
    revised = False
    if gate_result["verdict"] == "REJECTED":
        revision = generator.revise(
            user_prompt, response.content, gate_result["hinweise"], system_prompt
        )
        package = parser.parse_response(revision.content)
        revised = True
        log.info("Artikel nach Revision übernommen: %s", package["title"])

    if dry_run:
        print_package(package, gate_result, revised)
        return 0

    # 4. Ghost-Draft
    draft = ghost.create_draft(
        package["title"], package["html"], package["excerpt"], package["tags"]
    )

    # 5. Backlog + State
    backlog.update(package.get("verworfene_kandidaten") or [], package["title"])
    state.mark_success()

    # 6. Briefing
    briefing.send_briefing(package, gate_result, revised, draft)
    log.info("Lauf erfolgreich abgeschlossen: %s", draft["edit_url"])
    return 0


def main(argv: list[str] | None = None) -> int:
    argparser = argparse.ArgumentParser(prog="vtm_autopilot", description="VTM Content-Autopilot")
    sub = argparser.add_subparsers(dest="command", required=True)
    run_parser = sub.add_parser("run", help="Täglichen Artikel-Lauf ausführen")
    run_parser.add_argument("--dry-run", action="store_true", help="Nicht schreiben/versenden")
    run_parser.add_argument("--force", action="store_true", help="Tageslock ignorieren")
    args = argparser.parse_args(argv)

    setup_logging()
    try:
        return run(dry_run=args.dry_run, force=args.force)
    except Exception as exc:  # noqa: BLE001 — jeder Fehler: Benachrichtigung + Exit ≠ 0
        log.exception("Lauf fehlgeschlagen")
        if not args.dry_run:
            briefing.send_error(exc)
        return 1


if __name__ == "__main__":
    sys.exit(main())
