"""Offer Native DV only on modes the kernel accepts (CroqueMr/xbmc#167)."""
import os
from pathlib import Path
import unittest

if not os.environ.get('KODI_NATIVE_SOURCE_TREE'):
    raise unittest.SkipTest('Set KODI_NATIVE_SOURCE_TREE to the patched Kodi tree')
TREE = Path(os.environ['KODI_NATIVE_SOURCE_TREE'])
CONTEXTS = {'xbmc/windowing/gbm/WinSystemGbmGLContext.cpp': 'CWinSystemGbmGLContext',
            'xbmc/windowing/gbm/WinSystemGbmGLESContext.cpp': 'CWinSystemGbmGLESContext'}


def body(text, signature):
    begin = text.index(signature)
    return text[begin:text.index('\n}\n', begin)]


class NativeDVKernelModes(unittest.TestCase):
    def test_kernel_backend_uses_the_1080p_and_2160p_rule(self):
        text = (TREE / 'xbmc/windowing/gbm/WinSystemGbm.cpp').read_text()
        rule = body(text, 'bool IsKernelNativeDVMode(const drmModeModeInfo* mode)')
        self.assertIn('mode->hdisplay == 1920 && mode->vdisplay == 1080', rule)
        self.assertIn('mode->hdisplay == 3840 && mode->vdisplay == 2160', rule)
        self.assertIn('DVOutputTimingRate(mode) > 0.0', rule)
        modes = body(text, 'bool CWinSystemGbm::SupportsKernelNativeDVMode(bool requireCurrentMode) const')
        self.assertIn('IsKernelNativeDVMode(m_DRM->GetSelectedMode())', modes)
        self.assertIn('IsKernelNativeDVMode(connector->GetModeForIndex(i))', modes)
        native = body(text, 'bool CWinSystemGbm::SupportsNativeDVOutput(bool requireCurrentMode) const')
        self.assertIn('backend == CDVBridgeState::Backend::KERNEL &&\n'
                      '          SupportsKernelNativeDVMode(requireCurrentMode)', native)
        # 720p HDR10 conversion still relies on the shared timing rule.
        self.assertNotIn('IsKernelNativeDVMode',
                         body(text, 'bool CWinSystemGbm::SupportsDVOutputMode(bool requireCurrentMode) const'))

    def test_quick_select_uses_the_current_mode(self):
        text = (TREE / 'xbmc/settings/SettingConditions.cpp').read_text()
        self.assertIn('if (window && inPlayback && (menu || hdr10Menu || hlgMenu || sdrMenu))', text)
        self.assertIn('caps.nativeDV = current.nativeDV;', text)

    def test_capabilities_follow_the_active_mode(self):
        for name, cls in CONTEXTS.items():
            with self.subTest(context=name):
                text = (TREE / name).read_text()
                refresh = body(text, f'void {cls}::RefreshNativeDVCapability()')
                self.assertIn('m_dvCapabilities.nativeDV = nativeDV;', refresh)
                self.assertIn('RefreshNativeDVCapability();',
                              body(text, f'void {cls}::PresentRender(bool rendered, bool videoLayer)'))
                self.assertIn('RefreshNativeDVCapability();',
                              body(text, f'bool {cls}::SetVideoOutput(const VideoPicture* picture)'))


if __name__ == '__main__':
    unittest.main()
