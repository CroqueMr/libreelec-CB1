"""Keep analyzer samples associated with the actual player-led presentation."""
import subprocess
import tempfile
import unittest

from test_native_video_source import TREE, body


class PlayerLedAnalyzerReceiptTests(unittest.TestCase):
    def test_submit_confirm_reject_and_queue_reset(self):
        source = (TREE / "xbmc/cores/VideoPlayer/VideoRenderers/DVBridgeGLES.cpp").read_text()
        submit = body(source, "std::optional<CDVBridgeGLES::PlayerLedFrame> CDVBridgeGLES::SubmitPlayerLed(")
        confirm = body(source, "bool CDVBridgeGLES::ConfirmPlayerLed(")
        self.assertIn("FinishStudioAnalyzer(true,static_cast<float>(m_playerLedPlan.policy.tv.peak_nits),true)", submit)
        self.assertIn("ConfirmPlayerLedAnalyzer(id,output.has_value())", confirm)
        self.assertNotIn("dvbridge_identity_equal(&m_pendingIdentity,&id)", confirm)

        def method(signature):
            start = source.index(signature)
            return source[start:source.index("{", start)] + body(source, signature)

        methods = "\n".join(method(signature) for signature in (
            "void CDVBridgeGLES::ResetPlayerLedCpu()",
            "void CDVBridgeGLES::ConfirmStudioAnalyzerPage()",
            "void CDVBridgeGLES::ConfirmPlayerLedAnalyzer(",
        ))
        program = r'''
#include <algorithm>
#include <cassert>
#include <memory>
#include <vector>
struct dvbridge_identity { unsigned stream, picture, revision; };
bool dvbridge_identity_equal(const dvbridge_identity* a, const dvbridge_identity* b)
{
  return a->stream == b->stream && a->picture == b->picture && a->revision == b->revision;
}
struct CDVBridgeGLES
{
  struct Receipt { dvbridge_identity identity; bool playerLed, pagePending; };
  std::unique_ptr<int> m_playerLedCpu = std::make_unique<int>(1);
  std::vector<Receipt> m_analyzerReceipts;
  unsigned collects{};
  void CollectStudioAnalyzer() { ++collects; }
  void ResetPlayerLedCpu();
  void ConfirmStudioAnalyzerPage();
  void ConfirmPlayerLedAnalyzer(const dvbridge_identity&, bool);
};
''' + methods + r'''
int main()
{
  CDVBridgeGLES bridge;
  const dvbridge_identity first{1,1,1}, next{1,2,1}, other{1,2,2}, rejected{1,3,1};
  bridge.m_analyzerReceipts = {
    {first,true,true}, {next,true,true}, {rejected,true,true}, {other,false,true}};
  bridge.ConfirmStudioAnalyzerPage();
  assert(bridge.m_analyzerReceipts[0].pagePending);
  assert(bridge.m_analyzerReceipts[1].pagePending);
  assert(!bridge.m_analyzerReceipts[3].pagePending);
  bridge.ConfirmPlayerLedAnalyzer(other,true); // wrong revision
  assert(bridge.m_analyzerReceipts[1].pagePending);
  bridge.ConfirmPlayerLedAnalyzer(first,true);
  assert(!bridge.m_analyzerReceipts[0].pagePending);
  assert(bridge.m_analyzerReceipts[1].pagePending);
  bridge.ConfirmPlayerLedAnalyzer(rejected,false);
  assert(bridge.m_analyzerReceipts.size()==3);
  bridge.ResetPlayerLedCpu();
  assert(!bridge.m_playerLedCpu);
  assert(bridge.m_analyzerReceipts.size()==2);
  assert(!bridge.m_analyzerReceipts[0].pagePending && !bridge.m_analyzerReceipts[1].playerLed);
}
'''
        with tempfile.TemporaryDirectory() as work:
            subprocess.run(["c++", "-std=c++20", "-Wall", "-Wextra", "-Werror",
                            "-x", "c++", "-", "-o", "check"], input=program,
                           text=True, cwd=work, check=True)
            subprocess.run(["./check"], cwd=work, check=True)
