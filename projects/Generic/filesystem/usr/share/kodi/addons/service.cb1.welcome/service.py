# SPDX-License-Identifier: GPL-2.0-or-later
"""One invitation for the 3.0 series, after LibreELEC's own wizard."""

from ipaddress import ip_address
import json
from pathlib import Path
import re
from xml.etree import ElementTree

import xbmc
import xbmcaddon
import xbmcgui
import xbmcvfs

SKIN = "skin.abyss"
PALETTE_FILES = ("Vert", "Ink", "Altair", "Frost", "Boreal")
# Row order is independent of the stored IDs used by existing installations.
THEME_ORDER = (1, 0, 2, 3, 4)
DEFAULT_PALETTE = THEME_ORDER[0]
STUDIO = "System.GetBool(dvbridge.studio)"
AVAILABLE = ("Window.IsActive(home) + !System.HasActiveModalDialog + "
             "!Player.HasMedia + !System.ScreenSaverActive")


def is_30(path=Path("/etc/os-release")):
    return bool(re.search(r'^VERSION="?CB1-R3\.0\.\d+(?:[-+][^"\n]*)?"?$',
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
    if not all(xbmc.getCondVisibility(condition) for condition in (
            STUDIO, "System.GetBool(services.webserver)",
            "System.GetBool(services.webserverauthentication)")):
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


class Welcome(xbmcgui.WindowXMLDialog):
    def onInit(self):
        self.done = False
        self.requested = set()
        setting = rpc("Settings.GetSettingValue", setting="cb1.palette") or {}
        self.pending_palette = self.saved_palette = setting.get("value", DEFAULT_PALETTE)
        if self.saved_palette not in range(len(PALETTE_FILES)):
            self.pending_palette = self.saved_palette = DEFAULT_PALETTE
        palette_preview(self, self.pending_palette)
        # Show local library art if available, otherwise the built-in cinema backdrop.
        if xbmc.getCondVisibility("Library.HasContent(movies)"):
            result = rpc("VideoLibrary.GetMovies", properties=["art"], limits={"end": 1}) or {}
            for movie in result.get("movies", []):
                art = movie.get("art", {})
                self.setProperty("backdrop", art.get("fanart", ""))
                self.setProperty("logo", art.get("clearlogo", ""))
        self.active = {10: xbmc.getSkinDir() == SKIN, 11: xbmc.getCondVisibility(STUDIO)}
        for key in self.active:
            self.getControl(key).setEnabled(not self.active[key])
            self.draw(key)
        self.setFocusId(14 + THEME_ORDER.index(self.saved_palette) if self.active[10] else 10)

    def draw(self, key):
        selected = self.active[key] or key in self.requested
        self.setProperty("selected" + str(key), "yes" if selected else "no")
        self.getControl(13).setEnabled(self.active[10] or bool(self.requested))
        next_page = self.active[10] or bool(self.requested & {10, 11})
        label = xbmcaddon.Addon().getLocalizedString(32019 if next_page else 32005)
        self.getControl(13).setLabel(f"[B]{label}[/B]")

    def onClick(self, key):
        if key in self.active and not self.active[key]:
            self.requested.symmetric_difference_update({key})
            self.draw(key)
        elif 14 <= key < 14 + len(THEME_ORDER):
            self.pending_palette = THEME_ORDER[key - 14]
            palette_preview(self, self.pending_palette)
            if self.pending_palette == self.saved_palette:
                self.requested.discard(14)
            else:
                self.requested.add(14)
            self.getControl(13).setEnabled(self.active[10] or bool(self.requested))
        elif key in (12, 13):
            if key == 12:
                self.requested.clear()
            self.show_rows = key == 13 and (self.active[10] or 10 in self.requested)
            self.done = True
            self.close()

    def onAction(self, action):
        if action.getId() in (10, 92, 216):
            self.onClick(12)


def choose_rows(monitor):
    # Skin activation and the shared palette reload are asynchronous. Let Kodi
    # finish the native confirmation (or revert) before opening a skin window.
    ready = False
    for _ in range(120):
        if monitor.waitForAbort(0.25) or not master():
            return
        now = xbmc.getSkinDir() == SKIN and xbmc.getCondVisibility(AVAILABLE)
        if ready and now:
            xbmc.executebuiltin("ActivateWindow(1127)")
            return
        ready = now


def run():
    if not is_30() or not master():
        return
    data = Path(xbmcvfs.translatePath("special://masterprofile/")) / "addon_data"
    marker = data / "service.cb1.welcome" / "seen-3.0"
    wizard = data / "service.libreelec.settings" / "oe_settings.xml"
    monitor = xbmc.Monitor()
    while not marker.exists() and not monitor.abortRequested() and master():
        if wizard_done(wizard) and xbmc.getCondVisibility(AVAILABLE):
            show_rows = False
            if xbmc.getSkinDir() == SKIN and xbmc.getCondVisibility(STUDIO):
                choices = set()
            else:
                dialog = Welcome("CB1Welcome.xml", str(Path(__file__).parent), "Default", "1080i")
                dialog.doModal()
                if not getattr(dialog, "done", False):
                    return
                choices = dialog.requested.copy()
                show_rows = dialog.show_rows
                palette = dialog.pending_palette
                del dialog
            if monitor.abortRequested() or not master():
                return
            marker.parent.mkdir(parents=True, exist_ok=True)
            marker.touch()
            if 11 in choices:
                if not xbmc.getCondVisibility(STUDIO):
                    xbmc.executebuiltin("CB1.ActivateStudio()", True)
                if xbmc.getCondVisibility(STUDIO) and master() and not monitor.abortRequested():
                    access = Access("CB1Access.xml", str(Path(__file__).parent), "Default", "1080i")
                    access.palette = palette
                    access.doModal()
                    del access
            if monitor.abortRequested() or not master():
                return
            if 14 in choices:
                rpc("Settings.SetSettingValue", setting="cb1.palette", value=palette)
            if 10 in choices and not monitor.abortRequested() and master() and xbmc.getSkinDir() != SKIN:
                if not activate_skin():
                    xbmcgui.Dialog().ok("CB1 Skins", xbmcaddon.Addon().getLocalizedString(32006))
                    return
            if show_rows:
                choose_rows(monitor)
            return
        if monitor.waitForAbort(1):
            return


if __name__ == "__main__":
    run()
