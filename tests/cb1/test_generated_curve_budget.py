"""Budget and pre-flip transaction from the actual generated DV implementation."""
from pathlib import Path
import subprocess
import tempfile
import unittest
from test_native_video_source import TREE, body

class GeneratedCurveBudget(unittest.TestCase):
    def test_real_budget_state_machine(self):
        with tempfile.TemporaryDirectory() as d:
            exe=Path(d)/'budget'
            subprocess.run(['g++','-std=c++20','-Wall','-Wextra','-Werror',
                            '-I',str(TREE/'xbmc/cores/VideoPlayer/VideoRenderers'),
                            str(Path(__file__).with_name('dtm_generated_admission.cpp')),
                            '-o',str(exe)],check=True)
            subprocess.run([str(exe)],check=True)

    def test_refuse_before_physical_flip(self):
        text=(TREE/'xbmc/windowing/gbm/WinSystemGbmGLESContext.cpp').read_text()
        handoff=text.index('gbm_bo* measuredBuffer = nullptr;')
        flip=text.index('FlipDVBridgePage(m_dvState, false, asynchronous, false, measuredBuffer);',handoff)
        guard=text[handoff:flip]
        for required in ('FinishGeneratedAdmission(true)', 'CompleteTransactionalBuffer(false)',
                         'm_dvBridge->Cancel()', 'return;', 'if (link && (!measuring || measuredBuffer))'):
            self.assertIn(required,guard)
        self.assertLess(guard.index('FinishGeneratedAdmission(true)'),guard.index('return;'))
    def test_recheck_selection_after_wait_before_admitting(self):
        renderer=(TREE/'xbmc/cores/VideoPlayer/VideoRenderers/DVBridgeGLES.cpp').read_text()
        function=body(renderer,'bool CDVBridgeGLES::FinishGeneratedAdmission(bool final)')
        after=function[function.index('glClientWaitSync'):function.index('gate.Finished')]
        self.assertIn('FrameOutputSettings(',after)
        self.assertIn('GetVideoProcessingGeneration()',after)
        self.assertIn('return false;',after)
