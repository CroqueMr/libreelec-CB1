# SPDX-License-Identifier: GPL-2.0-or-later
"""Install the exact Piers resource packs used by the setup guide, even offline."""
import hashlib
import json
from pathlib import Path
import sys
from xml.etree import ElementTree as ET
from zipfile import ZipFile

ROOT = Path(__file__).parent
FILES = ("addon.xml", "resources/langinfo.xml", "resources/strings.po", "icon.png")


def install(dest):
    pins = json.loads((ROOT / "sources.json").read_text())
    for name, pin in pins.items():
        archive = ROOT / pin["url"].rsplit("/", 1)[1]
        if hashlib.sha256(archive.read_bytes()).hexdigest() != pin["sha256"]:
            raise ValueError(f"{name}: wrong Kodi language archive")
        with ZipFile(archive) as pack:
            addon = ET.fromstring(pack.read(name + "/addon.xml"))
            if (addon.get("id") != name or not name.startswith("resource.language.")
                    or addon.find("extension[@point='kodi.resource.language']") is None):
                raise ValueError(f"{name}: expected a Kodi language resource")
            for path in FILES:
                output = dest / name / path
                output.parent.mkdir(exist_ok=True, parents=True)
                output.write_bytes(pack.read(f"{name}/{path}"))


if __name__ == "__main__":
    install(Path(sys.argv[1]))
