# SPDX-License-Identifier: GPL-2.0-or-later
"""Profile changes must not wait on release discovery or retain an old settings interpreter."""
from pathlib import Path
import runpy
import sys
import tempfile
import time
import unittest


PACKAGE = Path(__file__).resolve().parents[2] / "packages/mediacenter/LibreELEC-settings"


class SettingsLifecycle(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.lib = Path(tmp.name)
        self.build = runpy.run_path(str(PACKAGE / "abyss.py"))

    def test_explicit_channel_is_the_first_fetch(self):
        updates = self.lib/"modules"/"updates.py"
        updates.parent.mkdir()
        windows = self.lib/"oeWindows.py"
        windows.write_text(
            "class Window:\n"
            "    def onClick(self,selectedMenuItem,selectedItem):\n"
            "            strTyp = selectedItem.getProperty('typ')\n"
        )
        updates.write_text(
            "class Module:\n"
            "    def load_values(self):\n"
            "        self.update_json = self.build_json()\n"
            "    def load_menu(self, focusItem):\n"
            "        self.refresh = True\n"
            "    def check_updates(self,url):\n"
            "        update_json = oe.load_url(url)\n"
        )
        self.build["defer_release_list"](updates)
        self.build["defer_release_list"](updates)
        import types
        from unittest.mock import Mock
        module = {}
        exec(updates.read_text(),module)
        addon = module["Module"]()
        addon.struct = {"update":{"settings":{"Channel":{}}}}
        addon.build_json = Mock(return_value={})
        addon.get_channels = lambda: ["stable","nightly"]
        addon.load_values()
        addon.load_menu(None)
        win = {"oe":types.SimpleNamespace(dictModules={"updates":addon})}
        exec(windows.read_text(),win)
        w = win["Window"]()
        action = dict(modul="updates",typ="button",action="cb1_refresh")
        item = types.SimpleNamespace(getProperty=action.get,setProperty=action.__setitem__)
        w.onClick(item,item)
        addon.build_json.assert_not_called()
        action["action"]="set_channel"
        w.onClick(item,item)
        addon.build_json.assert_called_once_with(notify_error=True)
        self.assertEqual(action["values"],"stable|nightly")

    def test_catalog_does_not_hold_a_closing_profile(self):
        class Closing:
            calls=0

            def abortRequested(self):
                self.calls+=1
                return self.calls>2

        query = runpy.run_path(str(PACKAGE/"cb1_catalog.py"))["query"]
        query.__globals__["_LOOKUP"]="import time; time.sleep(20)"
        start=time.monotonic()
        self.assertIsNone(query("unused",Closing(),sys.executable))
        self.assertLess(time.monotonic()-start,3)
        query.__globals__["_LOOKUP"]="import sys; sys.stdout.buffer.write(sys.stdin.buffer.read())"
        from types import SimpleNamespace
        self.assertEqual(query("message", SimpleNamespace(abortRequested=lambda:False), sys.executable),
                         "message")

    def test_private_dbus_session(self):
        target=self.lib/"dbus_utils.py"
        target.write_text(
            "BUS = ravel.system_bus()\n"
            "class Loop:\n"
            "    def __init__(self):\n"
            "        self.is_stopped = False\n"
            "    async def run(self):\n"
            "        while not self.is_stopped:\n"
            "            await asyncio.sleep(1)\n"
            "        self.loop.close()\n"
            "    def stop(self):\n"
            "        self.is_stopped = True\n"
        )
        self.build["private_bus"](target)
        result=target.read_text()
        compile(result,str(target),"exec")
        self.assertIn("private=True",result)
        self.assertIn("self.loop.call_soon_threadsafe(self.done.set)",result)
        self.assertIn("await self.done.wait()",result)
        self.assertLess(result.index("BUS.connection.close()"),result.index("self.loop.close()"))


if __name__=="__main__":
    unittest.main()
