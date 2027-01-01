# SPDX-License-Identifier: GPL-2.0-or-later
"""Blank the local display without shutting down Kodi."""
from pathlib import Path
import sys
import xbmc
import xbmcgui

HOME = xbmcgui.Window(10000)


class Curtain(xbmcgui.WindowXMLDialog):
    def onAction(self, action):
        # A stray pointer motion or the release of the original key is not a wake.
        if action.getId() not in (0, 107) and self.armed:
            self.wake = True


def dark(display):
    if HOME.getProperty("CB1.Blanked"):
        return
    monitor = xbmc.Monitor()
    inhibit = not xbmc.getCondVisibility("System.IdleShutdownInhibited")
    player = xbmc.Player()
    panel = Curtain("Curtain.xml", str(Path(__file__).parent), "Default", "1080i")
    panel.wake = panel.armed = False
    HOME.setProperty("CB1.Blanked", "1")
    try:
        if inhibit:
            xbmc.executebuiltin("InhibitIdleShutdown(true)", True)
        if player.isPlayingVideo():
            player.stop()
        panel.show()
        # Wait for the stopped event before watching for new playback.
        for _ in range(25):
            if not player.isPlayingVideo() or monitor.waitForAbort(.08):
                break
        if player.isPlayingVideo() or monitor.waitForAbort(.2):
            return
        if display:
            HOME.setProperty("CB1.PanelRequest", "blank")
        panel.armed = True
        was_audio = player.isPlayingAudio()
        while not monitor.waitForAbort(.12):
            if panel.wake or player.isPlayingVideo() or (player.isPlayingAudio() and not was_audio):
                break
            was_audio = player.isPlayingAudio()
    finally:
        HOME.clearProperty("CB1.Blanked")
        if not monitor.abortRequested():
            if display:
                HOME.setProperty("CB1.PanelRequest", "wake")
            panel.close()
            if inhibit:
                xbmc.executebuiltin("InhibitIdleShutdown(false)", True)


if __name__ == "__main__":
    action = sys.argv[1] if len(sys.argv) > 1 else ""
    if action == "off" and xbmc.getCondVisibility("System.CanPowerDown"):
        message = 44381
        if xbmcgui.Dialog().yesno(xbmc.getLocalizedString(44380), xbmc.getLocalizedString(message),
                                  nolabel=xbmc.getLocalizedString(222), yeslabel=xbmc.getLocalizedString(44380)):
            xbmc.executebuiltin("Powerdown()")
    elif action in ("screen", "blank"):
        dark(action == "screen")
