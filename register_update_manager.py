# SPDX-License-Identifier: GPL-3.0-only
"""Register a Hyper-Chill checkout with Moonraker's update manager."""

import glob
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import tempfile
import time
import urllib.request


UPDATER = "update_manager Hyper-Chill"
OFFICIAL_ORIGIN = re.compile(
    r"(?:https://github\.com/|git@github\.com:|ssh://git@github\.com/)"
    r"Hyperdrive-Design/Hyper-Chill(?:\.git)?/?$", re.IGNORECASE)


def sections(config, seen=None):
    """Collect section names from the main config and its active includes."""
    if seen is None:
        seen = set()
    if config.resolve() in seen:
        return set()
    seen.add(config.resolve())
    names = set()
    for line in config.read_text(encoding="utf-8-sig").splitlines():
        match = re.match(r"^\s*\[([^\]]+)\]", line)
        if not match:
            continue
        name = match.group(1).strip()
        if name.lower().startswith("include "):
            pattern = config.parent / name.split(None, 1)[1]
            for included in glob.glob(str(pattern)):
                if Path(included).is_file():
                    names.update(sections(Path(included), seen))
        else:
            names.add(name.lower())
    return names


def register(checkout, config, origin):
    existing = sections(config)
    if UPDATER.lower() in existing:
        print("Hyper-Chill Update Manager entry already exists.")
        return False

    block = "\n"
    if "update_manager" not in existing:
        block += "[update_manager]\n\n"
    block += (
        "# Hyperdrive Design Hyper-Chill Klipper extension\n"
        f"[{UPDATER}]\n"
        "type: git_repo\n"
        "channel: dev\n"
        f"path: {checkout}\n"
        f"origin: {origin}\n"
        "primary_branch: main\n"
        "is_system_service: False\n"
        "managed_services: klipper\n"
    )

    # Resolve a symlink so a linked Moonraker configuration remains linked.
    config = config.resolve()
    with tempfile.NamedTemporaryFile(
            dir=config.parent, prefix=config.name + ".hyper-chill-backup-",
            delete=False) as backup:
        backup_path = Path(backup.name)
    shutil.copy2(config, backup_path)
    with tempfile.NamedTemporaryFile(
            dir=config.parent, prefix=".hyper-chill-", delete=False) as staged:
        staged_path = Path(staged.name)
    try:
        shutil.copy2(config, staged_path)
        with staged_path.open("ab") as output:
            output.write(("\n" + block).encode("utf-8"))
        os.replace(staged_path, config)
    finally:
        staged_path.unlink(missing_ok=True)
    print(f"Registered Hyper-Chill in {config}")
    print(f"Moonraker configuration backup: {backup_path}")
    return True


def api(base, endpoint, method="GET"):
    request = urllib.request.Request(base.rstrip("/") + endpoint, method=method)
    with urllib.request.urlopen(request, timeout=3) as response:
        return json.load(response)["result"]


def reload_moonraker(config):
    """Use the standard local API or a specifically selected Moonraker URL."""
    base = os.environ.get("HYPER_CHILL_MOONRAKER_URL")
    standard = Path.home() / "printer_data/config/moonraker.conf"
    if not base and config.resolve() != standard.resolve():
        print("Restart the corresponding Moonraker instance to activate the updater.")
        return
    base = base or "http://127.0.0.1:7125"
    try:
        update_status = api(base, "/machine/update/status")
        updaters = update_status["version_info"]
        if any(name.lower() == "hyper-chill" for name in updaters):
            print("Hyper-Chill is available in Update Manager.")
            return
        if update_status.get("busy"):
            print("An update is in progress. Restart Moonraker after it finishes.")
            return
    except (OSError, ValueError, KeyError):
        # A host without the update manager enabled may not expose this endpoint.
        pass
    try:
        status = api(base, "/printer/objects/query?print_stats&virtual_sdcard")
        status = status["status"]
        if (status["print_stats"]["state"] in ("printing", "paused")
                or status["virtual_sdcard"]["is_active"]):
            print("Printer is busy. Restart Moonraker when the print is finished.")
            return
        api(base, "/server/restart", "POST")
        for _ in range(10):
            time.sleep(1)
            try:
                updaters = api(base, "/machine/update/status")["version_info"]
                if any(name.lower() == "hyper-chill" for name in updaters):
                    print("Hyper-Chill is available in Update Manager.")
                    return
            except (OSError, ValueError, KeyError):
                continue
    except (OSError, ValueError, KeyError):
        pass
    print("Update Manager entry is saved. Restart Moonraker to activate it if needed.")


def main():
    checkout = Path(sys.argv[1]).resolve()
    config = Path(sys.argv[2]).expanduser()
    origin = subprocess.run(
        ["git", "-C", str(checkout), "remote", "get-url", "origin"],
        capture_output=True, text=True, check=False).stdout.strip()
    if not OFFICIAL_ORIGIN.fullmatch(origin):
        print("Hyper-Chill is installed. Clone the official GitHub repository to enable automatic updates.")
        return
    if not config.is_file():
        raise SystemExit(f"Moonraker configuration not found: {config}")
    register(checkout, config, origin)
    reload_moonraker(config)


if __name__ == "__main__":
    main()
