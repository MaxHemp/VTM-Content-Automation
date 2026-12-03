"""Resume a prepared editorial package without generating another Ghost draft."""

import logging

from . import backlog, briefing, ghost, state, watchdog

log = logging.getLogger(__name__)


def prepare(journal: dict, package: dict, gate_result: dict, revised: bool) -> None:
    channels = briefing.configured_channels()
    journal["pending"] = {
        "date": state._today_iso(),
        "package": package,
        "gate": gate_result,
        "revised": revised,
        "draft": None,
        "draft_started": False,
        "backlog_done": False,
        "channels": {channel: "pending" for channel in channels},
    }
    state.save(journal)


def resume(journal: dict, *, delivery_only: bool = False) -> int:
    pending = journal["pending"]
    package = pending["package"]
    if pending["draft"] is None:
        if delivery_only or pending["draft_started"]:
            raise state.StateError(
                "No confirmed Ghost draft. Reconcile Ghost and state manually; "
                "no second POST will be attempted."
            )
        # Persist intent BEFORE the external side effect. A lost response or crash
        # leaves an uncertain intent rather than allowing a duplicate draft.
        pending["draft_started"] = True
        state.save(journal)
        draft = ghost.create_draft(
            package["title"], package["html"], package["excerpt"], package["tags"]
        )
        if not isinstance(draft, dict) or not draft.get("id") or not draft.get("edit_url"):
            raise state.StateError("Ghost returned no confirmed draft identity")
        pending["draft"] = draft
        state.save(journal)

    if not pending["backlog_done"]:
        backlog.update(package.get("verworfene_kandidaten") or [], package["title"])
        pending["backlog_done"] = True
        state.save(journal)

    subject = f"VTM Draft: {package['title']}"
    message = briefing.build_briefing_text(
        package, pending["gate"], pending["revised"], pending["draft"]
    )
    failures = []
    for channel, status in pending["channels"].items():
        if status == "sent":
            continue
        if status == "sending":
            failures.append(f"{channel}: previous delivery uncertain; reconcile manually")
            continue
        if status not in ("pending", "failed"):
            raise state.StateError(f"Unknown delivery status for {channel}")
        pending["channels"][channel] = "sending"
        state.save(journal)
        try:
            briefing.send_channel(channel, subject, message)
        except Exception as exc:
            log.exception("Delivery failed on %s", channel)
            pending["channels"][channel] = "failed"
            state.save(journal)
            failures.append(f"{channel}: {type(exc).__name__}")
        else:
            pending["channels"][channel] = "sent"
            state.save(journal)
    if failures:
        raise briefing.BriefingError("; ".join(failures))

    journal["last_success"] = pending["date"]
    journal["last_completed_at"] = watchdog.stamp()
    del journal["pending"]
    state.save(journal)
    log.info("Run completed: %s", pending["draft"]["edit_url"])
    return 0
