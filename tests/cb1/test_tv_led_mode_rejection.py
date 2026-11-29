"""Only a rejected TV-led modeset is reported as an HDMI mode rejection."""
from pathlib import Path
import subprocess
import tempfile
import unittest

from test_native_video_source import TREE, body


class TVLedModeRejectionTests(unittest.TestCase):
    def test_activation_failure_reason_is_scoped_to_modeset_validation(self):
        program = r'''
#include <cassert>
#include <string_view>
#include "utils/DVBridgeOutputRetry.h"
#include "cores/VideoPlayer/DVDCodecs/Video/DVPlaybackInfo.h"
int main() {
  using namespace DVBRIDGE;
  OutputRetry retry;
  assert(!retry.ModeTestRejected());
  retry.Failed(EINVAL);
  assert(!retry.ModeTestRejected() && !retry.CanRetry(EINVAL, true));
  retry.Reset();
  retry.Failed(EINVAL, true);
  assert(retry.ModeTestRejected() && retry.Count() == 1 && retry.Error() == EINVAL);
  assert(!retry.CanRetry(EINVAL, true));
  retry.Reset();
  retry.Failed(EOPNOTSUPP, true);
  assert(retry.ModeTestRejected());
  retry.Reset();
  retry.Failed(EBUSY, true);
  assert(!retry.ModeTestRejected() && retry.CanRetry(EBUSY, true));
  retry.Failed(EIO);
  assert(!retry.ModeTestRejected() && !retry.CanRetry(EBUSY, true));
  retry.Reset();
  assert(!retry.ModeTestRejected() && retry.Count() == 0);
  assert(CDVPlaybackInfo::ReasonLabel(OutputReason::TVLedModeRejected) == 41345);
  assert(std::string_view(CDVPlaybackInfo::Reason(OutputReason::TVLedModeRejected)) ==
         "tv-led-hdmi-mode-rejected");
  assert(CDVPlaybackInfo::ReasonLabel(OutputReason::ActivationFailed) == 40846);
}
'''
        with tempfile.TemporaryDirectory() as directory:
            binary = Path(directory) / 'check.exe'
            built = subprocess.run(['c++', '-std=c++20', '-I', str(TREE/'xbmc'),
                                    '-x', 'c++', '-', '-o', str(binary)],
                                   input=program, capture_output=True, text=True)
            self.assertEqual(built.returncode, 0, built.stderr)
            run = subprocess.run([str(binary)], capture_output=True, text=True)
            self.assertEqual(run.returncode, 0, run.stderr)

    def test_reason_follows_actual_atomic_test_and_both_renderers(self):
        atomic = (TREE/'xbmc/windowing/gbm/drm/DRMAtomic.cpp').read_text(encoding='utf-8')
        commit = body(atomic, 'bool CDRMAtomic::DrmAtomicCommit(')
        self.assertIn('m_dvActivating && !m_dvRestoring', commit)
        self.assertIn('m_dvRetry.Failed(error, modeTest)', commit)
        self.assertIn('reject("atomic-test", testError, (flags & DRM_MODE_ATOMIC_ALLOW_MODESET) != 0)', commit)
        for renderer in ('GL', 'GLES'):
            source = (TREE/f'xbmc/windowing/gbm/WinSystemGbm{renderer}Context.cpp').read_text(encoding='utf-8')
            recover = body(source, f'bool CWinSystemGbm{renderer}Context::RecoverDVActivation()')
            self.assertIn('m_dvRejectedRoute == DVBRIDGE::OutputRoute::NativeDV &&', recover)
            self.assertIn('drm->DVActivationModeTestRejected()', recover)
            self.assertIn('m_dvActivationReason = reason;', recover)
            self.assertIn('NativeFailure(reason,', recover)
        strings = (TREE/'addons/resource.language.en_gb/resources/strings.po').read_text(encoding='utf-8')
        self.assertIn('msgctxt "#41345"\nmsgid "TV-led Dolby Vision: HDMI mode rejected (RGB 8-bit required)."', strings)
