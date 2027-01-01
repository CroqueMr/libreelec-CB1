"""Enhanced information must not reuse another skin's cached vanilla dialog."""
import os
from pathlib import Path
import subprocess
import tempfile
import unittest


@unittest.skipUnless(os.environ.get('KODI_NATIVE_SOURCE_TREE'), 'Set patched Kodi source tree')
class ProcessInfoSkinRecoveryTests(unittest.TestCase):
    def test_each_open_loads_the_selected_information_panel(self):
        tree = Path(os.environ['KODI_NATIVE_SOURCE_TREE'])
        source = (tree / 'xbmc/dialogs/GUIDialogPlayerProcessInfo.cpp').read_text()

        def body(signature):
            start = source.index('{', source.index('CGUIDialogPlayerProcessInfo::' + signature))
            depth, end = 1, start + 1
            while depth:
                depth += (source[end] == '{') - (source[end] == '}')
                end += 1
            return source[start:end]

        program = r'''
#include <cassert>
#include <chrono>
#include <string>
#define HAVE_DVBRIDGE
constexpr int GUI_MSG_WINDOW_INIT=1;
constexpr int LOGDEBUG=0;
struct CLog {template<class... Args> static void Log(Args&&...) {}};
namespace DVBRIDGE {
 bool enabled=true, debug=false;
 bool EnhancedInfoEnabled() {return enabled;}
 bool OverlayDebugEnabled() {return debug;}
 using OverlayClock=std::chrono::steady_clock;
 unsigned OverlayElapsedUs(OverlayClock::time_point) {return 0;}
 constexpr char PLAYER_INFO_CB1[]="player-info-cb1", PLAYER_INFO_KODI[]="player-info-kodi";
 struct Trace {
  const char* kind{};
  unsigned openedMs{};
  void Observe(const char* value) {kind=value;}
 } overlayTrace;
}
struct RESOLUTION_INFO {int width,height;RESOLUTION_INFO(int w,int h):width(w),height(h){}};
struct CGUIMessage {
 int type;
 std::string param;
 int GetMessage() const {return type;}
 const std::string& GetStringParam() const {return param;}
};
constexpr int FONT_STYLE_NORMAL=0,FONT_STYLE_BOLD=1,FONT_STYLE_UPPERCASE=8;
namespace XFILE {struct CFile {static bool estuary;static bool Exists(const std::string& file) {
 if(file=="special://skin/fonts/AbyssTabs.ttf") return estuary;
 return estuary && file=="special://xbmc/addons/skin.estuary/fonts/NotoSans-Regular.ttf";}};
 bool CFile::estuary=true;}
struct LangInfo {struct Locale {std::string GetLanguageCode() const {return "en";}}; Locale GetLocale() const {return {};}} g_langInfo;
struct FontManager {
 int loads=0,analyzerTitles=0,tabs=0;std::string face;
 void LoadTTF(const char* name, const std::string& file, unsigned, unsigned, int size, int style,
              bool, float, float, const RESOLUTION_INFO*) {
  if(std::string(name)=="CB1.AnalyzerTab"){
    assert(size==21);
    if(XFILE::CFile::estuary) assert(file=="special://skin/fonts/AbyssTabs.ttf" && style==FONT_STYLE_NORMAL);
    else assert(file==face && style==FONT_STYLE_BOLD);
    ++tabs;
    return;
  }
  assert(file==face);
  if(std::string(name)=="CB1.AnalyzerTitle"){
    assert(size==24 && style==FONT_STYLE_BOLD);
    ++analyzerTitles;
  } else ++loads;
 }
} g_fontManager;
TAB_FONT
struct Value {std::string value;std::string asString() const {return value;}};
struct GUI {
 std::string palette="Vert", held;
 int loads=0, releases=0;
 GUI& GetColorManager() {return *this;}
 GUI& GetTextureManager() {return *this;}
 std::string GetCB1PlayerPanel() const {return palette+(palette=="Ink" ? "/cb1-switch-flat.png" : "/cb1-switch-panel.png");}
 const std::string& Load(const std::string& path) {
  assert(held.empty());
  ++loads;
  held=path;
  return held;
 }
 void ReleaseTexture(const std::string& path) {
  assert(!held.empty() && held==path);
  ++releases;
  held.clear();
 }
} gui;
struct CServiceBroker {static GUI* GetGUI() {return &gui;}};
// Only resource I/O is replaced; the production message handler is executed below.
struct CGUIDialog {
 enum {KEEP_IN_MEMORY, LOAD_ON_GUI_INIT};
 int m_loadType=KEEP_IN_MEMORY, parses=0, preloads=0;
 bool m_active=false;
 Value xml{"DialogPlayerProcessInfo.xml"};std::string loaded;bool m_windowLoaded=false;
 RESOLUTION_INFO resolution{1280,720};
 Value GetProperty(const char*) const {return xml;}
 void SetProperty(const char*,const std::string& file) {xml.value=file;}
 virtual void OnWindowUnload() {}
 void FreeResources(bool unload) {if(unload) {OnWindowUnload();m_windowLoaded=false;}}
 void SetCoordsRes(RESOLUTION_INFO value) {resolution=value;}
 void SetInitialVisibility() {assert(!m_active && m_windowLoaded);++preloads;}
 virtual void AllocResources(bool forceLoad) {
  if(forceLoad || !m_windowLoaded) {loaded=xml.value;m_windowLoaded=true;++parses;}
 }
 bool OnMessage(CGUIMessage& message) {
  if(message.type==GUI_MSG_WINDOW_INIT) {m_active=true;AllocResources(false);m_active=false;}
  return true;
 }
};
struct CGUIDialogPlayerProcessInfo : CGUIDialog {
 CGUIDialogPlayerProcessInfo() CONSTRUCTOR
 std::string m_panelTexture;
 void OnWindowUnload() override UNLOAD
 void AllocResources(bool forceLoad) override ALLOC
 bool expanded=false;
 bool ShowScope(bool on, bool audio, bool large) {return expanded=on && audio && large;}
 bool OnMessage(CGUIMessage& message) BODY
};
int main() {
 CGUIDialogPlayerProcessInfo dialog;CGUIMessage open{GUI_MSG_WINDOW_INIT};
 assert(dialog.m_loadType==CGUIDialog::LOAD_ON_GUI_INIT);
 g_fontManager.face="special://xbmc/addons/skin.estuary/fonts/NotoSans-Regular.ttf";
 dialog.AllocResources(false);
 assert(dialog.preloads==1 && dialog.parses==1 && dialog.loaded=="special://xbmc/media/cb1/DialogPlayerProcessInfo.xml");
 assert(gui.held=="special://xbmc/media/cb1/Vert/cb1-switch-panel.png");
 assert(g_fontManager.loads==8 && g_fontManager.analyzerTitles==1 && g_fontManager.tabs==1);
 dialog.OnMessage(open);
 assert(gui.loads==1 && gui.releases==0);
 assert(dialog.parses==1 && dialog.preloads==1);
 assert(dialog.loaded=="special://xbmc/media/cb1/DialogPlayerProcessInfo.xml");
 // Skin reload must discard the old layout and use the new font set.
 gui.palette="Ink";
 dialog.FreeResources(true);
 dialog.FreeResources(true);
 assert(gui.held.empty() && gui.releases==1);
 g_fontManager.loads=0;g_fontManager.analyzerTitles=0;g_fontManager.tabs=0;
 // Without Estuary's Noto Sans the panel keeps Kodi's bundled DejaVu Sans.
 XFILE::CFile::estuary=false;g_fontManager.face="special://xbmc/media/Fonts/arial.ttf";
 dialog.OnMessage(open);
 assert(dialog.parses==2 && g_fontManager.loads==8 && g_fontManager.analyzerTitles==1);
 assert(gui.held=="special://xbmc/media/cb1/Ink/cb1-switch-flat.png");
 assert(g_fontManager.tabs==1);
 assert(dialog.resolution.width==1920 && dialog.resolution.height==1080);
 DVBRIDGE::debug=true;DVBRIDGE::enabled=false;dialog.OnMessage(open);
 assert(dialog.loaded=="DialogPlayerProcessInfo.xml");
 assert(DVBRIDGE::overlayTrace.kind==DVBRIDGE::PLAYER_INFO_KODI);
 CGUIDialogPlayerProcessInfo vanilla;
 assert(vanilla.m_loadType==CGUIDialog::KEEP_IN_MEMORY);
 vanilla.OnMessage(open);
 assert(vanilla.loaded=="DialogPlayerProcessInfo.xml");
 assert(gui.held.empty() && gui.loads==2 && gui.releases==2);
 DVBRIDGE::enabled=true;
 dialog.loaded="foreign-skin-vanilla.xml";dialog.m_windowLoaded=true;
 dialog.OnMessage(open);
 assert(dialog.parses==4 && dialog.preloads==1);
 assert(dialog.loaded=="special://xbmc/media/cb1/DialogPlayerProcessInfo.xml");
 assert(DVBRIDGE::overlayTrace.kind==DVBRIDGE::PLAYER_INFO_CB1);
 assert(!dialog.expanded);
 CGUIMessage other{42,"omniphony"};dialog.OnMessage(other);
 assert(!dialog.expanded);
 CGUIMessage audio{GUI_MSG_WINDOW_INIT,"omniphony"};dialog.OnMessage(audio);
 assert(dialog.expanded);
 assert(dialog.loaded=="special://xbmc/media/cb1/DialogPlayerProcessInfo.xml");
 dialog.FreeResources(true);
 assert(gui.held.empty() && gui.loads==3 && gui.releases==3);
}
'''
        tab_font = (tree / 'xbmc/dialogs/CB1TabFont.h').read_text()
        program = program.replace('TAB_FONT', tab_font[tab_font.index('namespace CB1'):])
        program = (program.replace('CONSTRUCTOR', body('CGUIDialogPlayerProcessInfo('))
                   .replace('UNLOAD', body('OnWindowUnload('))
                   .replace('ALLOC', body('AllocResources('))
                   .replace('BODY', body('OnMessage(')))
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            (root / 'test.cpp').write_text(program)
            built = subprocess.run(['c++', '-std=c++20', str(root / 'test.cpp'), '-o', str(root / 'test')],
                                   capture_output=True, text=True)
            self.assertEqual(built.returncode, 0, built.stderr)
            ran = subprocess.run([str(root / 'test')], capture_output=True, text=True)
            self.assertEqual(ran.returncode, 0, ran.stderr)


if __name__ == '__main__':
    unittest.main()
