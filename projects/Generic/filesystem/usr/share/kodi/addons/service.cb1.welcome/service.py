# SPDX-License-Identifier: GPL-2.0-or-later
"""Continue the first run, or invite an existing installation once."""

from ipaddress import ip_address
import json
from pathlib import Path
import re
from xml.etree import ElementTree

import xbmc
import xbmcaddon
import xbmcgui
import xbmcvfs

from bootstrap import build_id

SKIN = "skin.abyss"
PALETTE_FILES = ("Vert", "Ink", "Altair", "Frost", "Boreal")
# Row order is independent of the stored IDs used by existing installations.
THEME_ORDER = (1, 0, 2, 3, 4)
DEFAULT_PALETTE = THEME_ORDER[0]
LOCAL_ACCESS = "System.GetBool(dvbridge.studiolocal)"
STUDIO = "System.GetBool(dvbridge.studio)"
AVAILABLE = ("Window.IsActive(home) + !System.HasActiveModalDialog + "
             "!Player.HasMedia + !System.ScreenSaverActive")


def supports_guide(path=Path("/etc/os-release")):
    return bool(re.search(r'^VERSION="?CB1-R(?:3\.(?:0|1|5)|4\.0)\.\d+(?:[-+][^"\n]*)?"?$',
                          path.read_text(encoding="utf-8"), re.MULTILINE))


def wizard_done(path):
    try:
        tree = ElementTree.parse(path)
    except (OSError, ElementTree.ParseError):
        return False
    return tree.findtext(".//settings/libreelec/wizard_completed") == "True"


def master():
    return xbmcvfs.translatePath("special://profile/") == xbmcvfs.translatePath("special://masterprofile/")


def rpc(method, **params):
    response = json.loads(xbmc.executeJSONRPC(json.dumps(
        {"jsonrpc": "2.0", "id": 1, "method": method, "params": params})))
    return response.get("result")


def activate_skin():
    details = rpc("Addons.GetAddonDetails", addonid=SKIN, properties=["enabled"])
    if not details:
        return False
    if not details["addon"]["enabled"]:
        if rpc("Addons.SetAddonEnabled", addonid=SKIN, enabled=True) != "OK":
            return False
    # Kodi owns the skin change, including the confirmation timer and rollback.
    return rpc("Settings.SetSettingValue", setting="lookandfeel.skin", value=SKIN) is True


def palette_preview(window, index):
    # Preview the actual Kodi colour file without reloading the current skin.
    window.setProperty("theme", str(index))
    window.setProperty("paletteName", "Slate" if index == 0 else PALETTE_FILES[index])
    path = xbmcvfs.translatePath(f"special://xbmc/media/cb1/{PALETTE_FILES[index]}.xml")
    try:
        colors = ElementTree.parse(path)
    except (OSError, ElementTree.ParseError):
        return
    for item in colors.findall("color"):
        window.setProperty(item.get("name"), item.text)


def connection_urls():
    # Use only the shared web server settings. Password entry and validation
    # stay in Kodi's native dialog, outside this add-on and its window properties.
    if not xbmc.getCondVisibility(STUDIO):
        return None
    if not xbmc.getCondVisibility(LOCAL_ACCESS) and not all(
            xbmc.getCondVisibility(condition) for condition in (
                "System.GetBool(services.webserver)", "System.GetBool(services.webserverauthentication)")):
        return None
    try:
        address = ip_address(xbmc.getIPAddress())
    except ValueError:
        return None
    if address.is_loopback or address.is_unspecified or address.is_multicast:
        return None
    if address.version == 6 and (address.is_link_local or address.ipv4_mapped):
        return None
    port = (rpc("Settings.GetSettingValue", setting="services.webserverport") or {}).get("value")
    if type(port) is not int or not 1 <= port <= 65535:
        return None
    host = f"[{address}]" if address.version == 6 else str(address)
    scheme = "https" if xbmc.getCondVisibility("System.GetBool(services.webserverssl)") else "http"
    studio = f"{scheme}://{host}:{port}/cb1/"
    return studio, studio + "remote/"


class Access(xbmcgui.WindowXMLDialog):
    def onInit(self):
        palette_preview(self, self.palette)
        self.refresh()

    def refresh(self):
        urls = connection_urls()
        label = 32015 if xbmc.getCondVisibility(LOCAL_ACCESS) else 32014
        self.setProperty("protection", xbmcaddon.Addon().getLocalizedString(label))
        self.setProperty("studio", urls[0] if urls else "")
        self.setProperty("remote", urls[1] if urls else "")
        self.setFocusId(13 if urls else 12)

    def onClick(self, key):
        if key == 12:
            self.refresh()
        elif key == 13:
            self.close()

    def onAction(self, action):
        if action.getId() in (10, 92, 216):
            self.close()


class Choice(xbmcgui.WindowXMLDialog):
    result = None

    def onInit(self):
        if self.initial == 12:
            current = rpc("Addons.GetAddonDetails", addonid=xbmc.getSkinDir(), properties=["name"]) or {}
            self.setProperty("skinname", current.get("addon", {}).get("name", "")[:80])
        if self.initial == 80:
            self.setProperty("tour","1")
        if self.initial in (81, 83):
            self.setProperty("summary", self.summary)
        self.setFocusId(self.initial)

    def onClick(self, key):
        if key in (12, 13, 14, 70, 71, 80, 81, 83):
            self.result = key
            self.close()

    def onAction(self, action):
        if action.getId() in (10, 92, 216):
            self.result = 0
            self.close()


def choose(filename, initial, summary=""):
    path = (str(Path(__file__).parent) if initial == 12 else
            xbmcvfs.translatePath("special://xbmc/addons/skin.abyss/"))
    dialog = Choice(filename, path, "Default", "1080i")
    dialog.initial = initial
    dialog.summary = summary
    dialog.doModal()
    return dialog.result


def ready(monitor):
    # Skin activation, language installs and palette reloads can each replace
    # a window asynchronously. Always wait for a stable, confirmed Home.
    stable = 0
    for _ in range(160):
        if monitor.waitForAbort(.1) or not master():
            break
        if xbmc.getSkinDir() == SKIN and xbmc.getCondVisibility(AVAILABLE):
            stable += 1
            if stable >= 4:
                return True
        else:
            stable = 0
    return False


def settings():
    palette = (rpc("Settings.GetSettingValue", setting="cb1.palette") or {}).get("value")
    return palette if palette in THEME_ORDER else DEFAULT_PALETTE


def palette_dialog(active):
    home = xbmcgui.Window(10000)
    home.setProperty("Abyss.ChoosingPalette", "1")
    try:
        index = xbmcgui.Dialog().select(xbmc.getLocalizedString(31751),
                                        [name(i) for i in THEME_ORDER], preselect=THEME_ORDER.index(active))
    finally:
        home.clearProperty("Abyss.ChoosingPalette")
    return THEME_ORDER[index] if 0 <= index < len(THEME_ORDER) else None


def name(index):
    return "Slate" if index == 0 else PALETTE_FILES[index]


def edit_sections(monitor):
    # RunScript returns before the editor is visible. Wait for it to open,
    # then let the user edit for as long as needed, including confirmations.
    xbmc.executebuiltin("RunScript(skin.abyss)", True)
    editor = "Window.IsVisible(AbyssSections.xml)"
    for _ in range(80):
        if xbmc.getCondVisibility(editor):
            break
        if monitor.waitForAbort(.05) or not master():
            return False
    while xbmc.getCondVisibility(editor):
        if monitor.waitForAbort(.1) or not master() or xbmc.getSkinDir() != SKIN:
            return False
    return ready(monitor)


def configure_skin(monitor):
    # RunScript starts asynchronously. Only the editor can tell an explicit
    # choice from a window being destroyed by a restart or a skin reload.
    home = xbmcgui.Window(10000)
    home.clearProperty("CB1.EditorResult")
    try:
        xbmc.executebuiltin("RunScript(skin.abyss,configure,welcome)", True)
        idle = 0
        while master() and not monitor.abortRequested() and xbmc.getSkinDir() == SKIN:
            result = home.getProperty("CB1.EditorResult")
            if result:
                return result == "done"
            if xbmc.getCondVisibility("Window.IsVisible(InkConfigure.xml)"):
                idle = 0
            else:
                idle += 1
            if idle >= 100 or monitor.waitForAbort(.1):
                return False
        return False
    finally:
        home.clearProperty("CB1.EditorResult")


def personalise(monitor):
    editor = "special://skin/resources/skins/Default/1080i/InkConfigure.xml"
    if Path(xbmcvfs.translatePath(editor)).is_file():
        start = Path(xbmcvfs.translatePath(editor.replace("InkConfigure","InkStart")))
        if start.is_file():
            answer = choose("InkStart.xml",80)
            if answer is None or monitor.abortRequested() or not master() or xbmc.getSkinDir()!=SKIN:
                return False
            if answer in (0,80):
                # Declining keeps the native defaults without storing overrides.
                return True
            if answer != 81:
                return False
        return configure_skin(monitor)
    # The previously shipped skin has only the separate layout and colour dialogs.
    current = palette = settings()
    was_scrolling = scroll = xbmc.getCondVisibility("Skin.HasSetting(Abyss.Scroller)")
    rows = True
    while master() and not monitor.abortRequested() and xbmc.getSkinDir() == SKIN:
        if rows:
            mode = choose("InkRows.xml", 71 if scroll else 70)
            if not mode:
                return mode == 0
            scroll = mode == 71
        selection = palette_dialog(palette)
        if selection is None:
            rows = True
            continue
        palette = selection
        summary = xbmc.getLocalizedString(31754 if scroll else 31753) + "   ›   " + name(palette)
        action = choose("InkTip.xml", 81, summary)
        if action is None or monitor.abortRequested() or not master():
            return False
        if not action:
            rows = False
            continue
        if scroll != was_scrolling:
            xbmc.executebuiltin("Skin.SetBool(Abyss.Scroller)" if scroll else "Skin.Reset(Abyss.Scroller)", True)
        if palette != current:
            rpc("Settings.SetSettingValue", setting="cb1.palette", value=palette)
        elif scroll != was_scrolling:
            xbmc.executebuiltin("ReloadSkin()")
        if not ready(monitor) or (action == 80 and not edit_sections(monitor)):
            return False
        final = choose("InkAdvanced.xml", 83, summary)
        if final is None or monitor.abortRequested() or not master() or xbmc.getSkinDir() != SKIN:
            return False
        return final in (0, 83)
    return False


class UpdateTools(xbmcgui.WindowXMLDialog):
    enabled = False
    accepted = False

    def onInit(self):
        self.setProperty("studio", "0")
        self.setProperty("photo", "auto")
        self.setFocusId(1600)

    def onFocus(self, key):
        if 1601 <= key <= 1603:
            self.setProperty("photo", str(key - 1601))

    def onClick(self, key):
        if key == 1600:
            self.enabled = not self.enabled
            self.setProperty("studio", str(int(self.enabled)))
        elif key in (1500, 1501):
            self.accepted = key == 1500 and self.enabled
            self.close()
        else:
            self.onFocus(key)

    def onAction(self, action):
        if action.getId() in (10, 92, 216):
            self.close()


def offer_access():
    path = xbmcvfs.translatePath("special://xbmc/addons/skin.abyss/")
    dialog = UpdateTools("InkTools.xml", path, "Default", "1080i")
    dialog.doModal()
    return dialog.accepted


def setup_access(monitor):
    if not xbmc.getCondVisibility(STUDIO):
        xbmc.executebuiltin("CB1.ActivateStudio()", True)
    if xbmc.getCondVisibility(STUDIO) and master() and not monitor.abortRequested():
        access = Access("CB1Access.xml", str(Path(__file__).parent), "Default", "1080i")
        access.palette = settings()
        access.doModal()
        del access


def run():
    if not supports_guide() or not master() or Path("/storage/.kodi.FAILED").exists():
        return
    root = Path(xbmcvfs.translatePath("special://masterprofile/")) / "addon_data"
    marker = root / "service.cb1.welcome/seen-3.0"
    dismissed = marker.with_name("skip-skin-invites")
    pending = marker.with_name("setup")
    access_seen = marker.with_name("seen-access")
    if ((marker.exists() or dismissed.exists()) and access_seen.exists()) or not pending.is_file():
        return
    try:
        version, step = pending.read_text().split()
        if build_id(Path("/usr/share")) != version:
            return
    except (OSError, ValueError):
        return
    wizard = root / "service.libreelec.settings/oe_settings.xml"
    monitor = xbmc.Monitor()
    while master() and not monitor.abortRequested():
        if wizard_done(wizard) and xbmc.getCondVisibility(AVAILABLE):
            break
        if monitor.waitForAbort(.25):
            return
    if not master() or monitor.abortRequested() or (marker.exists() and step != "upgrade-access"):
        return
    # The wizard records the choice before writing its completion flag.
    record = pending.read_text().split()
    if len(record) != 2 or record[0] != version:
        return
    step = record[1]
    if step in ("invite", "upgrade-access") and not access_seen.exists():
        if not xbmc.getCondVisibility(STUDIO) and offer_access() and master() and not monitor.abortRequested():
            setup_access(monitor)
        if monitor.abortRequested() or not master():
            return
        access_seen.touch()
    if step == "upgrade-access":
        return
    if step == "invite":
        if dismissed.exists():
            return
        if xbmc.getSkinDir() == SKIN:
            marker.touch()
            return
        answer = choose("CB1Welcome.xml", 12)
        if answer is None or monitor.abortRequested() or not master():
            return
        if answer == 14:
            dismissed.touch()
        if answer != 13:
            marker.touch()
            return
        configured = (root / SKIN / "settings.xml").is_file()
        if not activate_skin():
            xbmcgui.Dialog().ok("CB1 Skins", xbmcaddon.Addon().getLocalizedString(32006))
            marker.touch()
            return
        if not ready(monitor):
            if master() and not monitor.abortRequested() and xbmc.getSkinDir() != SKIN:
                marker.touch()
            return
        if configured:
            marker.touch()
            return
    elif step not in ("tools", "access", "rows") or xbmc.getSkinDir() != SKIN:
        return
    if not ready(monitor):
        return
    # Keep Kodi's own password and theme dialogs on the same Ink backdrop.
    xbmcgui.Window(10000).setProperty("CB1.FirstRun", "1")
    try:
        if step == "access":
            setup_access(monitor)
        if master() and not monitor.abortRequested():
            access_seen.touch()
            temp = pending.with_suffix(".tmp")
            temp.write_text(version + " rows")
            temp.replace(pending)
            if ready(monitor) and personalise(monitor) and master() and not monitor.abortRequested():
                marker.touch()
    finally:
        xbmcgui.Window(10000).clearProperty("CB1.FirstRun")


if __name__ == "__main__":
    run()
