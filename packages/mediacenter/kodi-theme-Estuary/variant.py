# SPDX-License-Identifier: GPL-2.0-only
"""Native controls and integrations available on LE × CB1."""
from pathlib import Path
import os
import shutil
from xml.etree import ElementTree as ET

ID = "skin.abyss"
HERE = Path(__file__).resolve().parent
COLORS = HERE.parents[2] / "projects/Generic/filesystem/usr/share/kodi/media/cb1"
LUEUR = "$INFO[System.CB1Palette,abyss/lueur-,.jpg]"
EDGE = "$INFO[System.CB1Palette,abyss/edge-,.png]"
BRAND = "libreelec-cb1-white"
POWER_CHOICES = True
EDGE_VISIBLE = "String.IsEqual(System.CB1WindowBorders,1)"
SYSTEM_WINDOW = "1128"
HIDE_PENDING_PARENT = False
SYSTEM_DIALOG = " | Window.IsVisible(1128)"
THEME_HINT = 42753
SAMPLES = (("cb1-infotv", "Player Info"), ("cb1-quick", "Quick Switch"), ("cb1-analyzer", "Signal Analyzer"),
           ("cb1-omniphony", "Omniphony"))
# Video tools resolve both icon states in panels.py. Keep the shared
# Classic surface pass from recolouring them as generic OSD buttons.
OSD_ICONS = ()
SIMPLE_LIST = " + String.IsEmpty(Window.Property(CB1.LldvStatus))"


def palette_active(name):
    return f"String.IsEqual(System.CB1Palette,{name})"


def palette_labels():
    slate = palette_active("Vert")
    return ((42754, slate), ("$INFO[System.CB1Palette]", "!" + slate))


def selector_button(button):
    # This layout already has the dedicated Display details button (9).
    # Kodi also supplies the generic action (5) for third-party skins.
    if button.find("param[@name='id']").get("value") == "5":
        ET.SubElement(button, "param", name="visible", value="String.IsEmpty(Window.Property(CB1.LldvStatus))")


def display_details(doc):
    from windows import put
    # Only the EDID layout has a visible action. The ordinary text viewer
    # keeps its hidden button for paging and Back.
    panel = doc.find(".//control[visible='!String.IsEmpty(Window.Property(CB1.LldvDetailLabels))']")
    holder = panel.find("control/include[@content='DefaultDialogButton']/..")
    action = holder.find("include")
    width, height, inset = 168, 58, 30
    put(holder, "left", str(int(panel.findtext("width")) - inset - width))
    put(holder, "top", str(int(panel.findtext("height")) - inset - height))
    action.find("param[@name='width']").set("value", str(width))
    ET.SubElement(action, "param", name="height", value=str(height))


def seek(timers):
    import panels as playback
    delta = ET.SubElement(timers, "timer")
    ET.SubElement(delta, "name").text = "abyssseekdelta"
    ET.SubElement(delta, "start").text = "Window.IsActive(fullscreenvideo) + !VideoPlayer.Content(LiveTV) + " + playback.SEEK_STEP
    ET.SubElement(delta, "reset").text = playback.SEEK_STEP
    ET.SubElement(delta, "stop").text = ("!Window.IsActive(fullscreenvideo) | !Player.HasVideo | "
                                         "Integer.IsGreaterOrEqual(Skin.TimerElapsedSecs(abyssseekdelta),1)")
    # Only Ink uses different colours for the shortcuts and progress.
    # Frost uses its blue track even if the global accent is turquoise.
    def video_colour(name, ink):
        return (f'<variable name="AbyssVideo{name}">'
                f'<value condition="String.IsEqual(System.CB1Palette,Ink)">{ink}</value>'
                '<value condition="String.IsEqual(System.CB1Palette,Frost)">CB1Track</value>'
                '<value>CB1Accent</value></variable>')

    return playback.seek_delta() + video_colour("Tool", "FFFFFFFF") + video_colour("Track", "CB1Track")


def video(base, dest, write):
    import panels as playback
    xml = dest / "xml"
    # Escape otherwise sends PreviousMenu, which bypasses a control's onback.
    keys = dest / "resources/keymaps"
    keys.mkdir(parents=True, exist_ok=True)
    back_windows = ("Home", "Music", "MusicPlaylist", "MovieInformation", "Settings", "PlayerSettings", "MediaSettings",
                    "InterfaceSettings", "PVRSettings", "ServiceSettings", "GameSettings",
                    "SystemSettings", "Profiles", "EventLog", "SystemInfo")
    mapping = "".join(f"<{w}><keyboard><escape>Back</escape></keyboard></{w}>" for w in back_windows)
    write(keys, "abyss-escape", f"<keymap>{mapping}</keymap>")
    seek = ET.parse(base / "xml/DialogSeekBar.xml").getroot()
    ET.SubElement(seek, "visible").text = "!Window.IsActive(videoosd) | VideoPlayer.Content(livetv)"
    playback.seek(seek, xml)
    write(xml, "DialogSeekBar", ET.tostring(seek, encoding="unicode"))
    write(xml, "VideoOSD", playback.osd(base / "xml"))
    write(xml, "Custom_1124_Analyzer", playback.analyzer())


def system(xml, write):
    import overview
    write(xml, "Custom_1128_System", overview.compact())
    write(xml, "SettingsSystemInfo", overview.details())


def prepare(dest):
    shutil.copytree(HERE / "abyss", dest, dirs_exist_ok=True)
    for name in ("LICENSE-abyss-jellyfin.txt", "CREDITS.md", "COPYING", "ARTWORK.txt", "APACHE.txt"):
        shutil.copyfile(Path(os.environ["CB1_ABYSS_SOURCE"]) / name, dest / name)
    from runtime import include
    include(dest, "glass.py", {"palette_backdrop": 'return page_backdrop(xbmc.getInfoLabel("System.CB1Palette"), kind)\n'})
    include(dest, "sections.py", {
        "library_hooks": (HERE / "library_hooks.py").read_text().split("\n", 1)[1] + "\n\n",
        "list_ready": "",
        "initial_action": "default_video_action()\n",
        "system_info": 'elif sys.argv[1:] == ["system"]:\n    from summary import populate\n    populate()\n',
    })
    include(dest, "sheets_runtime.py", {
        "theme_hooks": (HERE / "theme_hooks.py").read_text().split("\n", 1)[1] + "\n\n",
    })


def finish(dest):
    import first_run
    first_run.install(dest)
    path = dest / "xml/MyVideoNav.xml"
    doc = ET.parse(path)
    doc.find("views").set("hideparent", "true")
    doc.write(path, encoding="UTF-8", xml_declaration=True)


def power_choices(content):
    # Keep Kodi capability checks, timers, restart and sign-out.
    shutdown = next((x for x in content if x.findtext("onclick") == "Powerdown()"), None)
    if shutdown is not None:
        content.remove(shutdown)
    for title, subtitle, icon, action in (
        ("$LOCALIZE[44380]", 44381, "Power", "off"),
        ("$LOCALIZE[44377]", 44378, "Monitor", "screen"),
        ("$LOCALIZE[44379]", 44378, "Monitor", "blank"),
    ):
        if action == "off" and shutdown is None:
            continue
        row = ET.Element("item")
        ET.SubElement(row, "label").text = title
        ET.SubElement(row, "label2").text = f"$LOCALIZE[{subtitle}]"
        ET.SubElement(row, "icon").text = f"abyss/{icon}.png"
        if action == "off":
            for guard in shutdown.findall("visible"):
                row.append(guard)
        else:
            ET.SubElement(row, "visible").text = ("!" if action == "blank" else "") + \
                "String.IsEqual(Window(Home).Property(CB1.DisplayReady),1)"
        for cmd in ("Dialog.Close(shutdownmenu,true)", "Dialog.Close(1120,true)",
                    f"RunScript(special://xbmc/addons/service.cb1.remote/power.py,{action})"):
            ET.SubElement(row, "onclick").text = cmd
        content.insert(0, row)
