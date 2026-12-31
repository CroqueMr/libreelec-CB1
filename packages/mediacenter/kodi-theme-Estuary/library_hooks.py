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


# The editor owns a draft until Apply. Build the preview from this draft,
# including disabled items and genre rows, without touching saved settings.
class PreviewSections(Sections):
    def preview(self):
        rows = self.draft[self.zone]
        position = self.getControl(90).getSelectedPosition()
        if not 0 <= position < len(rows):
            return
        tabs = self.zone == "Tab"
        # Keep Home pinned while the rest of the preview follows the selection.
        count = 4 if tabs else 2
        visible = [i for i, row in enumerate(rows) if row[2] and row[0] != "Home"]
        before = sum(i < position for i in visible)
        start = max(0, min(before - (count - 1), len(visible) - count))
        shown = ([0] if tabs else []) + visible[start:start+count]
        for n in range(5 if tabs else 2):
            title = rows[shown[n]][1] if n < len(shown) else ""
            self.setProperty("preview" + str(n), title)
            if not tabs and n < len(shown):
                key = rows[shown[n]][0]
                art = list(CONFIG["Row"]).index(key) % 5 if key in CONFIG["Row"] else 4
                self.setProperty("art" + str(n), str(art))

    def onInit(self):
        super().onInit()
        self.preview()

    def onClick(self, key):
        super().onClick(key)
        if key in (90, 91, 92):
            self.preview()

    def onAction(self, action):
        super().onAction(action)
        if action.getId() in (1, 2, 3, 4, 5, 6, 104, 105) and self.getFocusId() == 90:
            self.preview()
