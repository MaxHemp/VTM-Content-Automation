"""Read-only deployment readiness check; no network, writes, API calls or credentials in output."""

import argparse
import hashlib
import importlib.util
import json
import shutil
import subprocess
from pathlib import Path
from urllib.parse import urlparse

from . import config, assets, render_assets, visual_lock


def check_masters(root):
    """Report only role coverage; never auto-approve a design."""
    coverage = {role: False for role in assets.ROLES}
    try:
        masters = json.loads((Path(root) / "registry.json").read_text(encoding="utf-8"))["masters"]
        for mid, master in masters.items():
            if master.get("status") != "APPROVED" or not str(master.get("approved_by", "")).strip():
                continue
            try:
                layout = master["renderer"]
                raw = render_assets.read_checked(Path(root), layout["base_file"], layout["base_sha256"])
                render_assets.read_checked(Path(root), layout["font_file"], layout["font_sha256"])
                reference = render_assets.read_checked(Path(root), master["reference_file"], master["reference_sha256"])
                # Verify actual clean base fixed pixels against the locked reference.
                for role in coverage:
                    if role in master["roles"]:
                        visual_lock.verify(raw, {"master_id": mid, "master_sha256": hashlib.sha256(reference).hexdigest()}, role, root)
                        coverage[role] = True
            except (OSError, KeyError, TypeError, ValueError, render_assets.RenderError, visual_lock.VisualLockError):
                continue
    except (OSError, KeyError, TypeError, ValueError):
        pass
    return coverage


def systemd_status(unit):
    if not shutil.which("systemctl"):
        return "unavailable"
    try:
        result = subprocess.run(["systemctl", "is-active", unit], capture_output=True,
                                text=True, timeout=5, check=False)
        return "active" if result.returncode == 0 and result.stdout.strip() == "active" else "not_confirmed"
    except (OSError, subprocess.SubprocessError):
        return "unavailable"


def inspect(host=False):
    key = config.GHOST_ADMIN_API_KEY
    parts = key.split(":")
    try:
        ghost_key = len(parts) == 2 and bool(parts[0]) and len(bytes.fromhex(parts[1])) == 32
    except ValueError:
        ghost_key = False
    channel = config.BRIEFING_CHANNEL.lower()
    channel_config = (
        channel in ("email", "webhook", "both")
        and (channel not in ("email", "both") or bool(config.SMTP_HOST and config.BRIEFING_FROM and config.BRIEFING_TO))
        and (channel not in ("webhook", "both") or urlparse(config.MAXBOT_WEBHOOK_URL).scheme == "https")
    )
    roles = check_masters(config.VISUAL_MASTER_DIR)
    checks = {
        "anthropic_key_present": bool(config.ANTHROPIC_API_KEY),
        "ghost_key_format": ghost_key,
        "ghost_https_configured": urlparse(config.GHOST_API_URL).scheme == "https",
        "briefing_configuration_present": channel_config,
        "approved_renderable_master_by_role": roles,
        "dependencies_present": all(importlib.util.find_spec(x) is not None for x in ("anthropic", "requests", "jwt", "PIL")),
        "article_timer": systemd_status("vtm-autopilot.timer") if host else "not_checked",
        "watchdog_timer": systemd_status("vtm-watchdog.timer") if host else "not_checked",
        "production_api_access": "not_checked",
        "external_alert_delivery": "not_checked",
        "real_article_visual_acceptance": "not_checked",
    }
    # Even an entirely green local configuration is not production proof.
    local_ok = all(checks[k] for k in ("anthropic_key_present", "ghost_key_format",
                                       "ghost_https_configured", "briefing_configuration_present",
                                       "dependencies_present")) and all(roles.values())
    return {"local_configuration_ready": local_ok, "production_verified": False, "checks": checks}


def main(argv=None):
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--host", action="store_true", help="Also read local systemd timer status")
    report = inspect(cli.parse_args(argv).host)
    print(json.dumps(report, indent=2))
    return 0 if report["local_configuration_ready"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
