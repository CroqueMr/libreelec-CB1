# SPDX-License-Identifier: GPL-2.0-only
def default_video_action():
    # Home providers and the native video window share Kodi's selection setting.
    # Initialise it once per profile. Later choices in Media settings take priority.
    if xbmc.getCondVisibility("Skin.HasSetting(Abyss.VideoActionSet)"):
        return
    params = {"setting": "myvideos.selectaction"}
    request = {"jsonrpc": "2.0", "id": 1, "method": "Settings.GetSettingValue", "params": params}
    action = json.loads(xbmc.executeJSONRPC(json.dumps(request))).get("result", {}).get("value")
    if action == 8:  # Kodi's default is Play.
        request["method"] = "Settings.SetSettingValue"
        params["value"] = 3  # Show information.
        if json.loads(xbmc.executeJSONRPC(json.dumps(request))).get("result") is not True:
            return
    elif action not in (0, 3, 7):
        return
    xbmc.executebuiltin("Skin.SetBool(Abyss.VideoActionSet)", True)


def remove_parent():
    # A hidden layout still occupies the first cell. Let Kodi construct the
    # list without "..", limiting the setting to the synchronous refresh.
    condition = "Window.IsActive(videos) + !System.HasActiveModalDialog + Container.HasParent"
    if not xbmc.getCondVisibility(condition):
        return
    path = xbmc.getInfoLabel("Container.FolderPath")
    # Sources reload after device discovery. A second refresh can put the
    # parent back under the cursor after the user has already moved.
    if path == "sources://video/":
        return
    setting = "filelists.showparentdiritems"

    def show(value):
        request = {"jsonrpc": "2.0", "id": 1, "method": "Settings.SetSettingValue",
                   "params": {"setting": setting, "value": value}}
        return json.loads(xbmc.executeJSONRPC(json.dumps(request))).get("result") is True

    if xbmc.getCondVisibility(f"System.GetBool({setting})") and show(False):
        try:
            if xbmc.getCondVisibility(condition) and path == xbmc.getInfoLabel("Container.FolderPath"):
                xbmc.executebuiltin("Container.Refresh", True)
        finally:
            show(True)
