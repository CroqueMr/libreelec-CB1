"""Exercise the renderer handoff of the ordinary output owner's HDR state."""
import unittest
from test_native_video_source import TREE, body
from test_ai_reentry import execute


class OrdinaryHDRHandoff(unittest.TestCase):
    def test_prepared_signal_updates_renderer_only_on_ordinary_handoff(self):
        renderer = (TREE / "xbmc/cores/VideoPlayer/VideoRenderers/LinuxRendererGLES.cpp").read_text()
        header = (TREE / "xbmc/windowing/gbm/WinSystemGbmGLESContext.h").read_text()
        owner = (TREE / "xbmc/windowing/gbm/WinSystemGbmGLESContext.cpp").read_text()
        prepared = body(owner, "bool CWinSystemGbmGLESContext::PrepareOrdinaryDVOutput(")
        self.assertIn("m_dvOrdinaryHDR = SetHDR(picture);", prepared)
        self.assertIn("SetGuiCompositing(m_dvOrdinaryHDR && picture", prepared)
        state = body(header, "std::optional<bool> PreparedOrdinaryHDR()")
        start = renderer.index("else if (!window->PrepareRendererFrame(picture, m_dvRequested))")
        self.assertIn("if (!window)\n      return false;", renderer[:start])
        self.assertIn("!window->PrepareRendererFrame(signal, m_dvRequested) || m_dvRequested", renderer[:start])
        start = renderer.index("return false;", start) + len("return false;")
        end = renderer.index("if (m_dvRequested && window->IsHdrComposite()", start)
        handoff = renderer[start:end]
        execute(r"""
#include <cassert>
#include <optional>
struct Window {
  bool m_dvOrdinaryFrame{}, m_dvStopPending{}, m_dvOrdinaryHDR{};
  std::optional<bool> PreparedOrdinaryHDR() const STATE
};
struct Renderer {
  bool m_dvRequested{}, m_passthroughHDR{}, m_reloadShaders{};
  void Sync(Window* window) { HANDOFF }
};
int main(){
  Window w; Renderer r;
  r.Sync(&w); assert(!r.m_passthroughHDR&&!r.m_reloadShaders);
  w.m_dvOrdinaryFrame=true; w.m_dvOrdinaryHDR=true;
  r.m_dvRequested=true;
  r.Sync(&w); assert(!r.m_passthroughHDR&&!r.m_reloadShaders);
  r.m_dvRequested=false;
  r.Sync(&w); assert(r.m_passthroughHDR&&r.m_reloadShaders);
  r.m_reloadShaders=false;
  r.Sync(&w); assert(r.m_passthroughHDR&&!r.m_reloadShaders);
  w.m_dvOrdinaryFrame=false;
  w.m_dvOrdinaryHDR=false;
  r.Sync(&w); assert(r.m_passthroughHDR&&!r.m_reloadShaders);
  w.m_dvOrdinaryFrame=true; w.m_dvStopPending=true;
  r.Sync(&w); assert(r.m_passthroughHDR&&!r.m_reloadShaders);
  w.m_dvStopPending=false; // ordinary SDR or rejected HDR uses false
  r.Sync(&w); assert(!r.m_passthroughHDR&&r.m_reloadShaders);
}
""".replace("STATE", state).replace("HANDOFF", handoff))
