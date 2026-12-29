# SPDX-License-Identifier: GPL-2.0-only
"""Read once per opening, off the Kodi render thread."""
import os
from pathlib import Path
import re
import shutil
import subprocess

import xbmc
import xbmcgui


def read(path):
    try:
        return Path(path).read_text(errors="replace")
    except OSError:
        return ""


def processor():
    cpu = next((s.split(":", 1)[1] for s in read("/proc/cpuinfo").splitlines()
                if s.startswith(("model name", "Hardware")) and ":" in s), "")
    cpu = re.sub(r"\s+(\d+-Core Processor|with Radeon.*)$", "", cpu.strip())
    return re.sub(r"\s+", " ", cpu.replace("(R)", "").replace("(TM)", "").split(" @")[0]).strip()


def graphics():
    # Keep both adapters on dual-GPU systems instead of guessing the active one.
    names = []
    try:
        output = subprocess.run(["lspci"], capture_output=True, timeout=1, text=True, check=True).stdout
        for line in output.splitlines():
            if not any(k in line for k in ("VGA compatible controller:", "Display controller:", "3D controller:")):
                continue
            name = line.split(": ", 1)[-1].split(" (rev")[0]
            name = name.replace("Advanced Micro Devices, Inc. [AMD/ATI]", "AMD").replace(" Corporation", "")
            names.append(name.replace("Alder Lake-N [UHD Graphics]", "UHD Graphics (Alder Lake-N)"))
    except (OSError, UnicodeError, subprocess.SubprocessError):
        pass
    if not names:
        for device in sorted(Path("/sys/class/drm").glob("card[0-9]*/device/driver")):
            if device.is_symlink():
                names.append(device.resolve().name)
    return " · ".join(names)


def populate():
    home = xbmcgui.Window(10000)
    def put(key, value):
        home.setProperty("Abyss.Info." + key, value or "—")
    release = dict(line.split("=", 1) for line in read("/etc/os-release").splitlines() if "=" in line)
    put("Build", release.get("VERSION", "").strip('"'))
    put("System", release.get("NAME", "").strip('"') + " " + release.get("VERSION_ID", "").strip('"'))
    put("Kernel", os.uname().release)
    put("CPU", processor())
    put("Memory", "")
    put("Storage", "")
    for key in ("Memory", "Storage"):
        home.setProperty("Abyss.Info." + key + "Percent", "0")
    mem = {p[0].strip(":"): int(p[1])*1024 for p in (l.split() for l in read("/proc/meminfo").splitlines())
           if len(p) > 1 and p[0] in ("MemTotal:", "MemAvailable:") and p[1].isdigit()}
    def usage(key, used, total):
        if not total:
            return
        put(key, f"{used / 2**30:.1f} / {total / 2**30:.1f} GiB")
        home.setProperty("Abyss.Info." + key + "Percent", str(round(100 * used / total)))
    if "MemTotal" in mem and "MemAvailable" in mem:
        usage("Memory", mem["MemTotal"]-mem["MemAvailable"], mem["MemTotal"])
    try:
        disk = shutil.disk_usage("/storage")
        usage("Storage", disk.used, disk.total)
    except OSError:
        pass
    put("GPU", graphics())
