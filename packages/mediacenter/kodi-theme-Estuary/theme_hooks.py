# SPDX-License-Identifier: GPL-2.0-only
# Keep saved Kodi values stable, independent of the order in the chooser.
THEMES = {1: "Ink", 0: "Slate", 2: "Altair", 3: "Frost", 4: "Boreal"}


def current_theme():
    current = rpc("Settings.GetSettingValue", setting="cb1.palette").get("value", 1)
    return THEMES.get(current, "Ink")


def apply_theme(name):
    key = next(k for k, title in THEMES.items() if title == name)
    return rpc("Settings.SetSettingValue", setting="cb1.palette", value=key)


def choose_theme():
    ids = list(THEMES)
    active = rpc("Settings.GetSettingValue", setting="cb1.palette").get("value", 1)
    current = ids.index(active) if active in THEMES else 0
    home = xbmcgui.Window(10000)
    home.setProperty("Abyss.ChoosingPalette", "1")
    try:
        choice = xbmcgui.Dialog().select(xbmc.getLocalizedString(31751), list(THEMES.values()), preselect=current)
    finally:
        home.clearProperty("Abyss.ChoosingPalette")
    if 0 <= choice < len(ids) and choice != current:
        # Kodi re-creates the skin on this setting. Pop nested dialogs before
        # requesting it and restore the same view after the new controls load.
        appearance = xbmc.getCondVisibility("Window.IsVisible(1125)")
        drawer = xbmc.getCondVisibility("Window.IsVisible(1120)")
        if appearance:
            xbmc.executebuiltin("Dialog.Close(1125,true)", True)
            if drawer:
                xbmc.executebuiltin("Dialog.Close(1120,true)", True)
        ok = rpc("Settings.SetSettingValue", setting="cb1.palette", value=ids[choice])
        if appearance:
            if ok:
                monitor = xbmc.Monitor()
                palette = "Vert" if not ids[choice] else THEMES[ids[choice]]
                for _ in range(80):
                    if monitor.waitForAbort(.05):
                        return
                    if xbmc.getInfoLabel("System.CB1Palette") == palette:
                        break
            if drawer:
                xbmc.executebuiltin("ActivateWindow(1120)")
                xbmc.executebuiltin("SetFocus(37)")
            xbmc.executebuiltin("ActivateWindow(1125)")
