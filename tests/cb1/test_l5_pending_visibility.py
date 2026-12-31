"""Run the shipped pending-admission guards across L5 visibility edges."""
import os
from pathlib import Path
import re
import subprocess
import tempfile
import unittest
from shipped_kodi import shipped_code

ROOT=Path(__file__).resolve().parents[2]

class PendingVisibility(unittest.TestCase):
    @unittest.skipUnless(os.environ.get('KODI_NATIVE_SOURCE_TREE'), 'Set patched Kodi source tree')
    def test_return_to_committed_picture_rekeys_after_subtitle_toggle(self):
        source = shipped_code('xbmc/cores/VideoPlayer/VideoRenderers/DVBridgeGLES.cpp')
        start = source.index('uint64_t revision =', source.index('CDVBridgeGLES::PrepareFrame('))
        end = source.index('  // A GUI rekey', start)
        route = source[source.index(';', start)+1:end]
        program = r'''
#include <cassert>
constexpr int DVBRIDGE_MODE_MASTER_REFERENCE = 5, REFERENCE = 9;
bool retires(int mode, int pending, bool pendingRaster, bool committedRaster, bool requestedRaster) {
  const struct { int binding; } base{1};
  const struct { int mode; } policy{mode};
  bool m_pending=true, m_hasCommitted=true;
  const int m_pendingBinding=pending,m_committedBinding=1,m_committedMode=mode;
  const bool m_pendingOverlayRequiresFullRaster=pendingRaster,
             m_committedOverlayRequiresFullRaster=committedRaster,
             m_overlayRequiresFullRaster=requestedRaster;
  const auto Cancel=[&]{m_pending=false;};
  @ROUTE@
  return !m_pending;
}
int main() {
  assert(retires(DVBRIDGE_MODE_MASTER_REFERENCE, 2, false, false, true));
  assert(retires(DVBRIDGE_MODE_MASTER_REFERENCE, 2, true, false, true));
  assert(retires(DVBRIDGE_MODE_MASTER_REFERENCE, 1, false, false, true));
  assert(!retires(DVBRIDGE_MODE_MASTER_REFERENCE, 1, true, false, true));
  assert(!retires(DVBRIDGE_MODE_MASTER_REFERENCE, 2, true, true, true));
  assert(retires(REFERENCE, 2, false, false, true));
}
'''.replace('@ROUTE@', route)
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            (root/'check.cpp').write_text(program)
            built = subprocess.run(['c++', '-std=c++20', str(root/'check.cpp'), '-o', str(root/'check')],
                                   capture_output=True, text=True)
            self.assertEqual(built.returncode, 0, built.stderr)
            result = subprocess.run([str(root/'check')], capture_output=True, text=True)
            self.assertEqual(result.returncode, 0, result.stderr)

    @unittest.skipUnless(os.environ.get('CB1_TEST_ENGINE'), 'Set patched CB1 engine source')
    def test_master_late_overlay_does_not_change_l5_reservation(self):
        source = (Path(os.environ['CB1_TEST_ENGINE']) / 'src/dvbridge_render.c').read_text()
        start = source.index('    bool changed=visible!=r->overlay_visible;',
                             source.index('bool dvbridge_render_dv_policy_update_overlay('))
        end = source.index('    s->prepacked=false;', start)
        program = r'''
#include <cassert>
enum { DVBRIDGE_MODE_MASTER_REFERENCE = 5, DVBRIDGE_MODE_REFERENCE_COMPACT = 9 };
struct Slot {
  struct { struct { struct { int mode; } policy; } value; } output;
  bool ready = true, overlay_dirty = false;
};
struct Renderer { bool overlay_visible, full; bool* context; bool explicit_l5; };
void dvbridge_set_overlay_visible(bool* full, bool value) { *full = value; }
unsigned refreshed = 0;
bool dve_refresh_candidate(Renderer*) { ++refreshed; return true; }
bool update(int mode, bool before, bool visible, bool& full, bool explicitL5 = false) {
  Renderer renderer{before, full, &full, explicitL5};
  Renderer* r = &renderer;
  Slot slot{};
  slot.output.value.policy.mode = mode;
  Slot* s = &slot;
  @UPDATE@
  return renderer.overlay_visible == visible;
}
int main() {
  bool full = true;
  assert(update(DVBRIDGE_MODE_REFERENCE_COMPACT, true, false, full, true) && full && refreshed == 0);
  full=false;
  assert(update(DVBRIDGE_MODE_REFERENCE_COMPACT, false, true, full, true) && !full && refreshed == 0);
  full=true;
  assert(update(DVBRIDGE_MODE_MASTER_REFERENCE, true, false, full) && full && refreshed == 0);
  assert(update(DVBRIDGE_MODE_MASTER_REFERENCE, false, true, full) && full && refreshed == 0);
  assert(update(DVBRIDGE_MODE_REFERENCE_COMPACT, true, false, full) && !full && refreshed == 1);
}
'''.replace('@UPDATE@', source[start:end])
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            (root/'check.cpp').write_text(program)
            built = subprocess.run(['c++', '-std=c++20', str(root/'check.cpp'), '-o', str(root/'check')],
                                   capture_output=True, text=True)
            self.assertEqual(built.returncode, 0, built.stderr)
            result = subprocess.run([str(root/'check')], capture_output=True, text=True)
            self.assertEqual(result.returncode, 0, result.stderr)

    def test_rgb_visibility_edges_reprepare_but_gui_redraw_reuses(self):
        source=os.environ.get('CB1_L5_KODI_SOURCE')
        if source:
            code=Path(source).read_text()
        else:
            code=shipped_code('xbmc/cores/VideoPlayer/VideoRenderers/DVBridgeGLES.cpp')
        guards=re.findall(r'if \((?:base.binding == m_pendingBinding &&\s*(?:revision|prediction.id.revision)|sameTransaction &&\s*m_pendingOverlayVisible|sameAITransaction && \(!m_direct).*?\)\s*return PollReady\(\)',code,re.S)
        ai_transaction=re.search(r'const bool sameAITransaction = .*?;',code,re.S)
        ai_transaction=ai_transaction.group(0) if ai_transaction else ''
        transaction=re.search(r'const bool sameTransaction = .*?;',code,re.S)
        transaction=transaction.group(0) if transaction else ''
        self.assertEqual(len(guards),2)
        functions=[]
        for i,guard in enumerate(guards):
            condition=guard.rsplit('return PollReady()',1)[0]
            functions.append('''bool admits%d(bool direct, bool contentChange, bool visibilityChange, bool pendingVisible=false,
                 bool rasterChange=false, bool pendingFullRaster=false) {
  struct {int binding;} base{1}; int m_pendingBinding=1,revision=1;
  struct {struct {int revision;} id;} prediction{{1}};
  struct {int revision;} m_pendingIdentity{1};
  struct Preferences {int revision; bool SameValues(const Preferences&) const {return true;}} preferences{1},m_requested{1};
  constexpr int DVBRIDGE_MODE_MASTER_REFERENCE=5;
  struct {int mode;} policy{DVBRIDGE_MODE_MASTER_REFERENCE}; int m_effectiveMode=policy.mode;
  bool m_direct=direct,allowPacked=true,sameGeometry=true;
  int m_pendingOverlayRevision=1,m_nativeOverlayRevision=contentChange||visibilityChange||rasterChange ? 2 : 1;
  bool m_pendingOverlayVisible=pendingVisible,m_overlayVisible=visibilityChange ? !pendingVisible : pendingVisible;
  bool m_pendingOverlayRequiresFullRaster=pendingFullRaster;
  bool m_overlayRequiresFullRaster=rasterChange ? !pendingFullRaster : pendingFullRaster;
''' % i + transaction + ai_transaction + condition + 'return true; return false;}')
        checks=[]
        for i in range(2):
            checks.append('''
  assert(!admits%d(false,false,true));
  assert(!admits%d(false,false,true,true));
  assert(admits%d(false,true,false,true));
  assert(admits%d(false,false,false));
  assert(!admits%d(true,true,false,true));
  assert(!admits%d(true,false,true));
  assert(admits%d(true,false,false));
''' % ((i,)*7))
        checks.append('''
  assert(!admits1(false, false, false, false, true));
  assert(!admits1(false, false, false, true, true, true));
  assert(admits1(false, false, false, true, false, true));
''')
        with tempfile.TemporaryDirectory() as temporary:
            root=Path(temporary)
            (root/'check.cpp').write_text('#include <cassert>\n'+'\n'.join(functions)+'\nint main(){'+'\n'.join(checks)+'}')
            subprocess.run(['c++','-std=c++20',str(root/'check.cpp'),'-o',str(root/'check')],check=True,capture_output=True)
            result=subprocess.run([str(root/'check')],capture_output=True,text=True)
            self.assertEqual(result.returncode,0,result.stderr)

if __name__=='__main__': unittest.main()
