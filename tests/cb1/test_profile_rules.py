"""Profile Rules use the existing startup choice snapshot, never the render loop."""
from pathlib import Path
import unittest
import subprocess
import tempfile
from test_native_video_source import TREE, body


class ProfileRules(unittest.TestCase):
    def test_native_editor_uses_the_same_catalogue_and_revisioned_writer(self):
        ui = (TREE / 'xbmc/dialogs/DVPlaybackModes.cpp').read_text()
        menu = body(ui, 'void ShowCircuitProfiles()')
        save = body(ui, 'bool SaveCircuitProfileRules(')
        self.assertIn('profileRules', menu)
        self.assertIn('profileRulesError', menu)
        self.assertIn('EditCircuitProfileRules(', menu)
        self.assertIn('EncodeProfileRules(rules)', save)
        self.assertIn('"saveProfileRules"', save)
        self.assertIn('HandleProcessingRequest(request, true)', save)
        self.assertNotIn('LldvTargetToken', save)
        self.assertNotIn('ProfileRuleStore', ui)

    def test_native_store_and_service(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            binary = root / 'profile-rules'
            subprocess.run(['c++', '-std=c++20', '-Wall', '-Wextra', '-Werror',
                            '-I' + str(TREE / 'xbmc'), str(Path(__file__).with_name('profile_rules.cpp')),
                            '-lpcre2-8', '-ltinyxml2', '-o', str(binary)], check=True)
            subprocess.run([str(binary), str(root / 'profiles.json')], check=True)
    def test_only_initial_stream_open_seeds_rules(self):
        player = (TREE / 'xbmc/cores/VideoPlayer/VideoPlayer.cpp').read_text()
        self.assertEqual(player.count('StartupPeakChoices(peak)'), 1)
        scope = body(player, 'bool CVideoPlayer::OpenVideoStream(')
        self.assertIn('m_dvStartupPlaybackPending && !pMenus && !m_isTestImage', scope)
        self.assertIn('hint.masteringMetadata', scope)
        self.assertLess(scope.index('StartupPeakChoices(peak)'), scope.index('player->OpenStream(hint)'))
        self.assertLess(scope.index('player->OpenStream(hint)'), scope.index('m_dvStartupPlaybackPending = false'))
        prefs = (TREE / 'xbmc/cores/VideoPlayer/DVDCodecs/Video/DVOutputSettings.h').read_text()
        seed = body(prefs, 'InitializeStartupPeakChoices(const CurveChoices& choices)')
        self.assertIn('OutputSettingsMutex()', seed)
        self.assertIn('pendingCurveSwitch', seed)
        self.assertIn('generatedOpening = true', seed)
        self.assertIn('InitializeStartupPeakChoices(*previousPeakChoices)', scope)
        self.assertIn('activeOutputSelectors->curveChoices = choices', seed)
        self.assertNotIn('ReadDefaultOutputSelectors', seed)
        self.assertNotIn('SelectOutputSettings', seed)
        runtime = (TREE / 'xbmc/cores/VideoPlayer/CB1ToneCurveRuntime.h').read_text()
        resolver = body(runtime, 'StartupPeakChoices(std::optional<double> peak)')
        self.assertIn('ProfileRuleStore(library).Read(rules)', resolver)
        self.assertIn('!rule->second.byPeak', resolver)
        self.assertIn('PeakRulesSupported(choice.source)', resolver)
        self.assertNotIn('StartupPeakChoices', body(runtime, '  ProfileSelection ProfileDefaults()'))
        self.assertNotIn('StartupPeakChoices', body(prefs, 'inline OutputPreferences FrameOutputSettings('))

    def test_startup_publication_and_failed_open_restore(self):
        prefs = (TREE/'xbmc/cores/VideoPlayer/DVDCodecs/Video/DVOutputSettings.h').read_text()
        implementation = body(prefs, 'InitializeStartupPeakChoices(const CurveChoices& choices)')
        program = r"""
#include <array>
#include <cassert>
#include <cstdint>
#include <mutex>
#include <optional>
#define CB1_HAS_HDR10_AI 1
using CurveChoices=std::array<uint64_t,3>;
struct Selectors{CurveChoices curveChoices;};
std::optional<Selectors> activeOutputSelectors=Selectors{{7,5,0}};
std::mutex mutex;
std::mutex& OutputSettingsMutex(){return mutex;}
bool pendingCurveSwitch=false,generatedOpening=true;
struct Edit {bool Active() const{return false;}} studioEdit;
uint64_t revision=0,generatedOpeningRevision=0;
CurveChoices last{};
void FrameOutputSettings(){
  if(last!=activeOutputSelectors->curveChoices){++revision;last=activeOutputSelectors->curveChoices;}
  if(generatedOpening){generatedOpeningRevision=revision;generatedOpening=false;}
}
std::optional<CurveChoices> InitializeStartupPeakChoices(const CurveChoices& choices) BODY
int main(){
  FrameOutputSettings();assert(revision==1&&generatedOpeningRevision==1);
  auto initial=activeOutputSelectors->curveChoices;
  CurveChoices peak{7,5,9}; // changing an unrelated slot must not invalidate generated admission
  auto prior=InitializeStartupPeakChoices(peak);
  assert(prior&&*prior==initial&&revision==2&&generatedOpeningRevision==2);
  assert(!InitializeStartupPeakChoices(peak)&&revision==2);
  assert(InitializeStartupPeakChoices(*prior)); // failed OpenStream restores the original startup choices
  assert(activeOutputSelectors->curveChoices==initial&&revision==3&&generatedOpeningRevision==3);
  pendingCurveSwitch=true;
  assert(!InitializeStartupPeakChoices(peak)&&activeOutputSelectors->curveChoices==initial&&revision==3);
}
""".replace('BODY', implementation)
        with tempfile.TemporaryDirectory() as directory:
            root=Path(directory); src=root/'test.cpp'; binary=root/'test'; src.write_text(program)
            subprocess.run(['c++','-std=c++20','-Wall','-Wextra','-Werror',str(src),'-o',str(binary)],check=True)
            subprocess.run([str(binary)],check=True)
    def test_save_uses_existing_owner_and_static_store_is_separate(self):
        server=(TREE/'xbmc/network/httprequesthandler/HTTPStudioHandler.cpp').read_text()
        gate=(TREE/'xbmc/network/httprequesthandler/CB1StudioProtocol.h').read_text()
        service=(TREE/'xbmc/cores/VideoPlayer/CB1ProcessingService.h').read_text()
        store=(TREE/'xbmc/cores/VideoPlayer/CB1ProfileRules.h').read_text()
        self.assertIn('op=="assign" || op=="saveProfileRules"',server)
        self.assertIn('"saveProfileRules"',gate)
        save=body(service, 'if (op == "saveProfileRules")')
        self.assertIn('ProfileRuleStore(m_library).Save',save)
        self.assertIn('ReadLldvTarget',save)
        self.assertNotIn('AssignChecked',save)
        self.assertIn('detail::ProfileLock lock(m_library.Path())',store)
        self.assertIn('detail::Replace(m_library.Path()+".rules.json"',store)


if __name__ == '__main__':
    unittest.main()
