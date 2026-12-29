"""A regraded native DV selection never modifies the ordinary Reference path."""
import unittest
from test_native_video_source import TREE, body
from test_ai_reentry import execute
from localization_helpers import catalog


class NativeDVCurve(unittest.TestCase):
    def test_route_is_separate_from_generated_hdr(self):
        dialog = (TREE / 'xbmc/dialogs/DVPlaybackModes.cpp').read_text()
        win = (TREE / 'xbmc/windowing/gbm/WinSystemGbmGLESContext.cpp').read_text()
        registry = (TREE / 'xbmc/cores/VideoPlayer/CB1ToneCurveChoices.h').read_text()
        self.assertIn('PlaybackChoice{CurveSource::Dv, 0, 0, 40812, CurveCircuit::DvToDvReference}', registry)
        self.assertIn('PlaybackChoices(CurveSourceFor(nativeSource), ai)', dialog)
        self.assertIn('circuit == CurveCircuit::DvToDvReference', dialog)
        self.assertIn('policy.mode == DVBRIDGE_MODE_REFERENCE_COMPACT && CB1::ToneCurves::HasCurveChoice(referenceCurve, preferences)', win)
        self.assertIn('policy.mode == DVBRIDGE_MODE_MASTER_REFERENCE && CB1::ToneCurves::HasCurveChoice(masterCurve, preferences)', win)
        self.assertIn('PlaybackChoice{CurveSource::Dv, 4, 0, 40913, CurveCircuit::DvToDvMaster}', registry)
        self.assertIn('HasCurveChoice(referenceCurve, preferences)', win)
        self.assertIn('authoredCurve ? &*authoredCurve : nullptr, authoredCurveName', win)
        self.assertIn('dvbridge_reference_curve_geometry_supported(policy.mode, geometry)', win)
        self.assertIn('PermitInheritedCurveRefusal(layer.sourceInfo.informationGeneration', win)
        self.assertIn('CircuitPresented(circuit, present) && present.output.nativeCurveGeometry', dialog)

    def test_reference_curve_uses_existing_transaction_only_when_selected(self):
        renderer = (TREE / 'xbmc/cores/VideoPlayer/VideoRenderers/DVBridgeGLES.cpp').read_text()
        prepare = body(renderer, 'CDVBridgeGLES::FrameStatus CDVBridgeGLES::PrepareFrame(')
        self.assertIn('const bool regradedDV = !expansion && dtm && dvbridge_mode_native_reference(policy.mode);', prepare)
        self.assertIn('dvbridge_mode_native_reference(policy.mode) && !allowPacked && !curve', prepare)
        self.assertRegex(prepare, r'm_advanced = (?:expansion \|\| )?regradedDV \|\|')
        self.assertIn('else if (regradedDV || policy.mode == DVBRIDGE_MODE_ENHANCED_DV)', prepare)
        self.assertIn('dvbridge_render_dv_reference_curve_prepare(m_renderer,&policy,&m_pendingIdentity,', prepare)
        self.assertIn('m_context->Retain(base.lease, enhancement ? enhancement->lease : nullptr)', prepare)
        self.assertIn('m_pendingMetadata = metadata', prepare)
        self.assertIn('enhancementBinding != base.binding', renderer)

    def test_native_overlay_reuses_the_regraded_pending_picture(self):
        renderer = (TREE / 'xbmc/cores/VideoPlayer/VideoRenderers/DVBridgeGLES.cpp').read_text()
        prepare = body(renderer, 'CDVBridgeGLES::FrameStatus CDVBridgeGLES::PrepareFrame(')
        self.assertIn('(m_effectiveMode == DVBRIDGE_MODE_STANDARD || dvbridge_mode_native_reference(m_effectiveMode))', prepare)
        stage = prepare.split('if (regradedDV)', 1)[1].split('else if (allowPacked', 1)[0]
        self.assertIn('dvbridge_render_dv_reference_curve_reuse', stage)
        self.assertIn('m_pendingCurveSourceRevision == m_committedCurveSourceRevision', stage)
        self.assertTrue('dvbridge_render_dv_reference_curve_prepare' in stage)
        self.assertTrue('dvbridge_render_dv_policy_update_overlay' in stage)
        self.assertTrue('m_nativeOverlayPrimed = true' in stage)

    def test_reference_regrade_polls_the_current_picture_within_the_existing_deadline(self):
        win=(TREE / 'xbmc/windowing/gbm/WinSystemGbmGLESContext.cpp').read_text()
        self.assertIn('const bool referenceRegrade = authoredDV && authoredCurve && dvbridge_mode_native_reference(policy.mode);', win)
        self.assertTrue('metadata.Data() && (referenceRegrade || policy.mode == DVBRIDGE_MODE_ENHANCED_DV' in win)
        self.assertTrue('const uint64_t waitNs = (prefetchFEL || referenceRegrade) && remaining > 0' in win)
        self.assertTrue('if (prefetchFEL || referenceRegrade || policy.mode == DVBRIDGE_MODE_HDR10PLUS)' in win)

    def test_master_regrade_metadata_and_capture_use_resolved_transport(self):
        renderer = (TREE / 'xbmc/cores/VideoPlayer/VideoRenderers/DVBridgeGLES.cpp').read_text()
        screenshot = body(renderer, 'bool CDVBridgeGLES::ReadScreenshot(')
        self.assertIn('const bool regraded=RegradedNativeDV()', screenshot)
        self.assertIn('dvbridge_candidate_color(policy ? policy->candidate : dvbridge_render_candidate(m_renderer)', screenshot)
        self.assertIn('color.nonlinear', screenshot)
        self.assertIn('!policy->value.resolved', screenshot)
        pack = body(renderer, 'bool CDVBridgeGLES::Pack(')
        self.assertIn('m_submission.resolveSerial == ready->resolve_serial', pack)
        self.assertIn('output.iptTransport = snapshot.policy.mode == DVBRIDGE_MODE_MASTER_REFERENCE && snapshot.policy.master_ipt', renderer)
        telemetry = (TREE / 'xbmc/cores/VideoPlayer/DVDCodecs/Video/DVStreamTelemetry.h').read_text()
        self.assertIn('output.authoredLegacy && !output.toneCurveRevision', telemetry)
        self.assertIn('output.nativeCurveGeometry = dvbridge_reference_curve_geometry_supported', renderer)
        panel = (TREE / 'xbmc/dialogs/GUIDialogPlayerProcessInfo.cpp').read_text()
        self.assertIn('Text(data.output.ignoreL5 ? 44841 : 44842)', panel)
        self.assertEqual(catalog(TREE)[44841], 'Reanalysed L1')
        self.assertEqual(catalog(TREE)[44842], 'Reanalysed L1 / L5')

    def test_reference_regrade_preserves_last_poll_failure(self):
        win=(TREE / 'xbmc/windowing/gbm/WinSystemGbmGLESContext.cpp').read_text()
        start=win.index('    // Completion during the last sleep still belongs to the current picture.')
        end=win.index('\n  }\n  // A paused final surface',start)
        fragment=win[start:end]
        execute(r'''
#include <cassert>
struct CDVBridgeGLES {
 enum class FrameStatus{Pending,Ready,Failed};
 FrameStatus result=FrameStatus::Failed;
 FrameStatus PollStatus(int){return result;}
 bool PollReady(){return PollStatus(0)==FrameStatus::Ready;}
};
using Status=CDVBridgeGLES::FrameStatus;
Status Finish(CDVBridgeGLES* m_dvBridge,bool referenceRegrade,Status status){
 FRAGMENT
 return status;
}
int main(){
 CDVBridgeGLES r;
 assert(Finish(&r,true,Status::Pending)==Status::Failed);
 assert(Finish(&r,false,Status::Pending)==Status::Pending);
 r.result=Status::Ready;
 assert(Finish(&r,true,Status::Pending)==Status::Ready);
 r.result=Status::Pending;
 assert(Finish(&r,true,Status::Pending)==Status::Pending);
}
'''.replace('FRAGMENT',fragment))


if __name__ == '__main__':
    unittest.main()
