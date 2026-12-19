"""CLI: python -m vtm_autopilot run [--dry-run] [--force]"""

import argparse
import logging
import sys
from logging.handlers import RotatingFileHandler

from . import backlog, briefing, config, delivery, editor_gate, generator, ghost, parser, state, watchdog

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
    if dry_run:
        return generate_run(dry_run=True)
    with state.locked():
        journal = state.read()
        if "pending" in journal:
            # Even --force cannot bypass an unfinished run.
            return tracked(journal, lambda: delivery.resume(journal))
        if not force and journal.get("last_success") == state._today_iso():
            log.info("Heute bereits erfolgreich gelaufen")
            return 0
        return tracked(journal, lambda: generate_run(journal=journal))


def retry_delivery() -> int:
    with state.locked():
        journal = state.read()
        if "pending" not in journal:
            log.info("Kein ausstehender Versand")
            return 0
        return tracked(journal, lambda: delivery.resume(journal, delivery_only=True))


def tracked(journal, operation):
    # Write a start marker before the first external call; a hard kill leaves
    # status=running for the independent watchdog to detect.
    journal["attempt"] = {"started_at": watchdog.stamp(), "status": "running"}
    state.save(journal)
    try:
        result = operation()
    except Exception:
        # Reload last durable checkpoint rather than overwriting it with a
        # possibly uncommitted in-memory side effect.
        latest = state.read()
        latest["attempt"]["status"] = "failed"
        state.save(latest)
        raise
    latest = state.read()
    latest["attempt"]["status"] = "finished"
    state.save(latest)
    return result


def review_package(package: dict) -> dict:
    """Hard title checks first, then the independent semantic editor gate."""
    try:
        parser.validate_titles(package)
    except parser.TitleRuleError as exc:
        # Use the existing single correction attempt; never pass violations to delivery.
        log.warning("VTM-Titelregel verletzt: %s", exc)
        return {"verdict": "REJECTED", "hinweise": exc.hints}
    return editor_gate.review(
        package["title"], package["excerpt"], package["html"], package["verworfene_kandidaten"]
    )


def generate_run(dry_run: bool = False, journal: dict | None = None) -> int:
    # 1. Kontext laden
    posts = ghost.get_recent_posts(limit=30)
    log.info("%d bestehende Artikel geladen", len(posts))
    backlog_entries = backlog.load()
    log.info("%d Backlog-Kandidaten geladen", len(backlog_entries))

    # 2. Haupt-Call
    system_prompt = generator.load_system_prompt()
    user_prompt = generator.build_user_prompt(posts, backlog.as_markdown(backlog_entries))
    response = generator.generate(user_prompt, system_prompt)
    package = parser.parse_response(response.content, check_title_rules=False)
    log.info("Artikel generiert: %s", package["title"])

    # 3. Chefredakteur-Gate + maximal eine Korrekturschleife
    gate_result = review_package(package)
    revised = False
    if gate_result["verdict"] == "REJECTED":
        revision = generator.revise(
            user_prompt, response.content, gate_result["hinweise"], system_prompt
        )
        package = parser.parse_response(revision.content, check_title_rules=False)
        revised = True
        log.info("Artikel revidiert: %s", package["title"])
        gate_result = review_package(package)

    if gate_result.get("verdict") != "APPROVED" or gate_result.get("parse_error"):
        raise editor_gate.GateError("Artikel hat keine gültige redaktionelle Freigabe")

    if dry_run:
        print_package(package, gate_result, revised)
        return 0

    if journal is None:
        raise state.StateError("Missing run journal")
    delivery.prepare(journal, package, gate_result, revised)
    return delivery.resume(journal)


def main(argv: list[str] | None = None) -> int:
    argparser = argparse.ArgumentParser(prog="vtm_autopilot", description="VTM Content-Autopilot")
    sub = argparser.add_subparsers(dest="command", required=True)
    run_parser = sub.add_parser("run", help="Täglichen Artikel-Lauf ausführen")
    run_parser.add_argument("--dry-run", action="store_true", help="Keine Schreib-/Versandaktionen; echte, ggf. kostenpflichtige API-Aufrufe")
    run_parser.add_argument("--force", action="store_true", help="Tageslock ignorieren")
    sub.add_parser("retry-delivery", help="Ausstehenden Versand ohne neue Ghost-Entwürfe wiederholen")
    args = argparser.parse_args(argv)

    setup_logging()
    try:
        if args.command == "retry-delivery":
            return retry_delivery()
        return run(dry_run=args.dry_run, force=args.force)
    except Exception as exc:  # noqa: BLE001 — jeder Fehler: Benachrichtigung + Exit ≠ 0
        log.exception("Lauf fehlgeschlagen")
        if args.command == "run" and not args.dry_run:
            briefing.send_error(exc)
        return 1


if __name__ == "__main__":
    sys.exit(main())
