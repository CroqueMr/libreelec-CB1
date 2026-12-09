"""Verify xbmcgui.Action handles != as well as == (xbmc/xbmc#30822, #30906)."""
import os
from pathlib import Path
import re
import unittest

if not os.environ.get('KODI_NATIVE_SOURCE_TREE'):
    raise unittest.SkipTest('Set KODI_NATIVE_SOURCE_TREE to the patched Kodi tree')
TREE = Path(os.environ['KODI_NATIVE_SOURCE_TREE'])


class ActionRichCompare(unittest.TestCase):
    def setUp(self):
        self.text = (TREE / 'xbmc/interfaces/swig/AddonModuleXbmcgui.i').read_text()

    def test_eq_does_not_replace_the_whole_richcompare_slot(self):
        # A tp_richcompare slot bound to __eq__ answers every operator as ==.
        self.assertNotRegex(
            self.text,
            r'%feature\("python:slot",\s*"tp_richcompare"[^;]*Action::__eq__')

    def test_ne_is_defined_and_negates_eq(self):
        self.assertIn('%feature("kwargs", "0") XBMCAddon::xbmcgui::Action::__ne__;', self.text)
        body = re.search(r'PyObject\* __ne__\(PyObject\* obj2\) \{(.*?)\n  \}', self.text, re.S)
        self.assertIsNotNone(body)
        self.assertIn('PyObject_RichCompare(o1, obj2, Py_NE)', body.group(1))
        self.assertIn('Py_RETURN_FALSE', body.group(1))
        self.assertIn('Py_DECREF(o1)', body.group(1))


if __name__ == '__main__':
    unittest.main()
