"""Keep the native SDR shader path when ordinary SDR output is restored (CroqueMr/xbmc#170)."""
import os
from pathlib import Path
import unittest

if not os.environ.get('KODI_NATIVE_SOURCE_TREE'):
    raise unittest.SkipTest('Set KODI_NATIVE_SOURCE_TREE to the patched Kodi tree')
TREE = Path(os.environ['KODI_NATIVE_SOURCE_TREE'])
CONTEXTS = {'xbmc/windowing/gbm/WinSystemGbmGLContext.cpp': 'CWinSystemGbmGLContext',
            'xbmc/windowing/gbm/WinSystemGbmGLESContext.cpp': 'CWinSystemGbmGLESContext'}


class OrdinarySDRShaderRestore(unittest.TestCase):
    def test_restore_keeps_native_sdr_colorimetry(self):
        for name, cls in CONTEXTS.items():
            with self.subTest(context=name):
                text = (TREE / name).read_text()
                begin = text.index(f'bool {cls}::PrepareOrdinaryDVOutput(const VideoPicture* picture)')
                prepare = text[begin:text.index('\n}\n', begin)]
                self.assertIn('SetColorimetry(picture, picture != nullptr);', prepare)
                self.assertNotIn('SetColorimetry(picture);', prepare)


if __name__ == '__main__':
    unittest.main()
