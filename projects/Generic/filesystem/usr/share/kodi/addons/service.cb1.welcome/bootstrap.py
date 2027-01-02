# SPDX-License-Identifier: GPL-2.0-or-later
"""Classify the storage *before* kodi-config creates the default profile."""

import json
from pathlib import Path
import re
import sys
from xml.etree import ElementTree as ET


def version(value):
    match = re.fullmatch(r"CB1-R(\d+)\.(\d+)\.(\d+)(?:[-+].*)?", str(value))
    return tuple(map(int, match.groups())) if match else ()


def upgrade(storage, current):
    pending = storage / ".cb1-update/pending"
    if (pending / "restore.json").exists():
        return False
    try:
        installed = json.loads((pending / "installed.json").read_text())["id"]
        previous = json.loads((pending / "origin.json").read_text())["id"]
    except (OSError, KeyError, TypeError, ValueError):
        return False
    return installed == current and bool(version(previous)) and version(previous) < version(current)


def build_id(share, release=Path("/etc/os-release")):
    # Development builds without the signed updater still have os-release.
    identity = share / "cb1-update/build.json"
    try:
        if identity.is_file():
            return json.loads(identity.read_text())["id"]
        for line in release.read_text().splitlines():
            if line.startswith("VERSION="):
                return line.partition("=")[2].strip('"')
    except (OSError, KeyError, TypeError, ValueError):
        return None


def prepare(storage, share):
    data = storage / ".kodi/userdata"
    state = data / "addon_data/service.cb1.welcome"
    pending = state / "setup"
    invited = (state / "seen-3.0").exists() or (state / "skip-skin-invites").exists()
    if ((invited and (state / "seen-access").exists()) or (storage / ".kodi.FAILED").exists()
            or not (share / "kodi/addons/skin.abyss/xml/Home.xml").is_file()):
        return
    current = build_id(share)
    if version(current)[:2] not in ((3, 0), (3, 1), (3, 5), (4, 0)):
        return
    if pending.exists() and pending.read_text().split()[:1] == [current]:
        return
    settings = data / "guisettings.xml"
    update = storage / ".cb1-update"
    if not data.exists() or not any(data.iterdir()):
        if any((update / name).exists() for name in ("pending", "last-healthy.json", "profile-restore")):
            return
        doc = ET.parse(share / "kodi/config/guisettings.xml")
        for key, value in (("lookandfeel.skin", "skin.abyss"), ("cb1.palette", "1")):
            for node in doc.findall(f"./setting[@id='{key}']"):
                doc.getroot().remove(node)
            ET.SubElement(doc.getroot(), "setting", id=key).text = value
        state.mkdir(parents=True, exist_ok=True)
        seed = state / "initial.xml"
        doc.write(seed, encoding="utf-8", xml_declaration=True)
        seed.replace(settings)
        page = "tools"
    elif settings.is_file() and upgrade(storage, current):
        page = "upgrade-access" if invited else "invite"
    else:
        return
    state.mkdir(parents=True, exist_ok=True)
    temp = state / "setup.tmp"
    temp.write_text(current + " " + page, encoding="utf-8")
    temp.replace(pending)


if __name__ == "__main__":
    prepare(Path(sys.argv[1]), Path("/usr/share"))
