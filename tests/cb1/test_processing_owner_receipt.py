"""The committed selection receipt is distinct from the renderer config revision."""
from pathlib import Path
import os
import subprocess
import tempfile
import unittest

from test_native_video_source import TREE, body


class ProcessingOwnerReceiptTests(unittest.TestCase):
    def test_periodic_receipt_reuses_renderer_profile_snapshot(self):
        adapter = (TREE / "xbmc/cores/VideoPlayer/CB1KodiProcessingService.h").read_text()
        read = body(adapter, "SessionReceipt Read(const SessionRequest& request)")
        self.assertIn("RunningCurves::Get().ProfileRevisionMatches(", read)
        self.assertNotIn("m_library.Read(", read)

    def test_render_cache_revision_does_not_replace_selection_receipt(self):
        player = TREE / "xbmc/cores/VideoPlayer"
        adapter = (player / "CB1KodiProcessingService.h").read_text()
        read = body(adapter, "SessionReceipt Read(const SessionRequest& request)")
        obsolete = body(adapter, "static SessionReceipt Obsolete(const SessionRequest& request)")
        runtime = (player / "CB1ToneCurveRuntime.h").read_text()
        program = r'''
#include "cores/VideoPlayer/CB1ProcessingService.h"
#include "cores/VideoProcessingInfo.h"
#include "cores/VideoPlayer/CB1ProcessingTarget.h"
#include <cassert>
#include <atomic>
#include <mutex>
using namespace CB1::Processing;
using namespace CB1::ToneCurves;
namespace ToneCurves = CB1::ToneCurves;

namespace DVBRIDGE {
struct OutputPreferences { uint64_t revision{31}; bool processingTweaks{true}; };
inline OutputPreferences prefs;
inline uint64_t frameOutputRevision{31};
struct Selectors { std::array<uint64_t, CIRCUITS.size()> curveChoices{}; };
inline std::optional<Selectors> activeOutputSelectors{Selectors{}};
struct Switch { uint64_t revision{}; };
inline std::optional<Switch> pendingCurveSwitch;
inline std::optional<OutputPreferences> InspectOutputSettings(){return prefs;}
inline std::mutex& OutputSettingsMutex(){static std::mutex lock;return lock;}
inline std::atomic<uint64_t> studioStoreEpoch{1};
inline uint64_t NextRevision(){static uint64_t r{};return ++r;}
}
namespace CB1::ToneCurves {
inline std::string profilePath;
inline std::string ProfileFile(){return profilePath;}
class RunningCurves {
 public:
 static RunningCurves& Get(){static RunningCurves curves;return curves;}
 bool ProfileRevisionMatches(uint64_t id,uint64_t revision) MATCH_PROFILE
 void Invalidate() INVALIDATE_PROFILE
 void InvalidateAssignments() INVALIDATE_ASSIGNMENTS
 uint64_t AssignedDefault(CurveCircuit circuit){
  RefreshProfileDefaults(ProfileFile());
  const auto* curve=m_snapshot.Assigned(circuit);
  return curve?curve->id:0;
 }
 uint64_t ProfileCacheRevision()const{return m_revision;}
 private:
 void RefreshProfile(const std::string& path) REFRESH_PROFILE
 void RefreshProfileDefaults(const std::string& path) REFRESH_DEFAULTS
 std::mutex m_mutex;
 std::string m_path;
 Snapshot m_snapshot;
 uint64_t m_revision{};
 bool m_assignmentsDirty{};
};
}
struct Cache {
 uint64_t generation{12}; VideoProcessingInfo video;
 uint64_t GetVideoProcessingGeneration()const{return generation;}
 VideoProcessingInfo GetVideoProcessingInfo()const{return video;}
};
struct CServiceBroker {
 static Cache& GetDataCacheCore(){static Cache cache;return cache;}
};
struct Session {
 const Library& m_library;
 CurveCircuit circuit{CurveCircuit::Hdr10Rendering};
 ProfileTarget target{};
 std::optional<CurveCircuit> m_activeCircuit(const DVBRIDGE::OutputPreferences&)const{
  return circuit;
 }
 bool m_presented(CurveCircuit circuit,const VideoProcessingInfo& video)const{
  return circuit==CurveCircuit::DvToLldv ? video.output.lldv.has_value() :
      video.outputType==VideoOutputType::HDR10;
 }
 ProfileTarget m_target(CurveCircuit,const DVBRIDGE::OutputPreferences&)const{return target;}
 static SessionReceipt Obsolete(const SessionRequest& request) OBSOLETE
 SessionReceipt Read(const SessionRequest& request)const READ
};
int main(int argc,char** argv){
 assert(argc==2);
 const Library library(argv[1]);Session session{library};
 ToneCurves::profilePath=argv[1];
 auto& cache=CServiceBroker::GetDataCacheCore();auto& video=cache.video;
 video.informationGeneration=12;video.outputType=VideoOutputType::HDR10;
 video.output.stream=5;video.output.picture=20;
 video.output.revision=44; // Profile/cache revision may exceed the selector revision.
 video.output.selectionRevision=31;
 ProfileTarget calibrated{1000,0,2,{},{},{}};
 video.output.target=1000;video.output.gamut=2;video.output.bits=8;
 assert(!CalibratedTargetPresented(calibrated,video.output));
 video.output.minimumLinkBits=10;
 assert(!CalibratedTargetPresented(calibrated,video.output));
 video.output.minimumLinkBits=12;
 assert(CalibratedTargetPresented(calibrated,video.output));
 video.output.gamut=1;
 assert(!CalibratedTargetPresented(calibrated,video.output));
 video.output.gamut=2;video.output.bits=10;video.output.minimumLinkBits=0;
 assert(CalibratedTargetPresented(calibrated,video.output));
 SessionRequest receipt{SessionOperation::Receipt,CurveCircuit::Hdr10Rendering,true,0,0,12,31};
 assert(session.Read(receipt).state==SessionState::Presented);
 video.output.selectionRevision=30; // A newer render-cache number cannot prove this selection.
 assert(session.Read(receipt).state==SessionState::Pending);
 video.output.selectionRevision=0;
 assert(session.Read(receipt).state==SessionState::Pending);
 video.output.selectionRevision=31;
 DVBRIDGE::pendingCurveSwitch=DVBRIDGE::Switch{0};
 assert(session.Read(receipt).state==SessionState::Pending);
 assert(DVBRIDGE::pendingCurveSwitch->revision==0);
 DVBRIDGE::pendingCurveSwitch=DVBRIDGE::Switch{31};
 assert(session.Read(receipt).state==SessionState::Pending);
 DVBRIDGE::pendingCurveSwitch.reset();
 assert(session.Read(receipt).state==SessionState::Presented);
 // State polling uses the same renderer snapshot until the native save
 // invalidates it. No repeated JSON read on every physical receipt.
 Curve saved;
 saved.name="Film";saved.route=Route::HdrToHdr10;saved.targetNits=1000;
 saved.curveEnabled=false;
 assert(library.SaveNew(saved)==Result::Ok);
 auto& remembered=DVBRIDGE::activeOutputSelectors->curveChoices[static_cast<size_t>(session.circuit)];
 remembered=video.output.toneCurveId=saved.id;
 video.output.toneCurveRevision=saved.revision;
 assert(session.Read(receipt).state==SessionState::Presented);
 auto& running=RunningCurves::Get();
 const auto cacheRevision=running.ProfileCacheRevision();
 const auto editEpoch=DVBRIDGE::studioStoreEpoch.load();
 assert(library.AssignChecked(CurveCircuit::Hdr10Native,saved.id,saved.revision,0)==Result::Ok);
 running.InvalidateAssignments();
 assert(running.AssignedDefault(CurveCircuit::Hdr10Native)==saved.id);
 assert(running.ProfileCacheRevision()==cacheRevision);
 assert(DVBRIDGE::studioStoreEpoch.load()==editEpoch);
 assert(session.Read(receipt).state==SessionState::Presented);
 assert(library.SaveChanges(saved)==Result::Ok);
 // The old physical frame still agrees with the renderer-owned snapshot.
 assert(session.Read(receipt).state==SessionState::Presented);
 RunningCurves::Get().Invalidate();
 assert(session.Read(receipt).state==SessionState::Pending);
 video.output.toneCurveRevision=saved.revision;
 assert(session.Read(receipt).state==SessionState::Presented);
 remembered=video.output.toneCurveId=video.output.toneCurveRevision=0;
 // An EDID/format change must not let an old accepted picture confirm
 // an Advanced profile transaction even if selector revision is unchanged.
 session.circuit=CurveCircuit::DvToLldv;
 receipt.circuit=CurveCircuit::DvToLldv;
 session.target.peak=2300.125f; session.target.black=.7f;
 session.target.primaries=LutPrimaries::CustomD65;
 session.target.xy=LutCoordinates(std::array<double,6>{.68,.32,.25,.70,.15,.05});
 session.target.transport={17,DVBRIDGE::LldvFormat::Y422_10,false,8};
 video.output.target=session.target.peak;
 video.output.displayBlack=session.target.black;
 video.output.lldv.emplace();
 video.output.lldv->primaries={.68,.32,.25,.70,.15,.05};
 video.output.lldv->connectorId=17;
 video.output.lldv->edidGeneration=8;
 video.output.lldv->transportBit=DVBRIDGE::LldvTransportBit(session.target.transport);
 assert(session.Read(receipt).state==SessionState::Presented);
 ++session.target.transport.edidGeneration;
 assert(session.Read(receipt).state!=SessionState::Presented);
 --session.target.transport.edidGeneration;
 session.target.transport.format=DVBRIDGE::LldvFormat::Y422_12;
 assert(session.Read(receipt).state!=SessionState::Presented);
 session.target.transport.format=DVBRIDGE::LldvFormat::Y422_10;
 session.target.black=.71f;
 assert(session.Read(receipt).state!=SessionState::Presented);
 session.target.black=.7f;
 assert(session.Read(receipt).state==SessionState::Presented);
 session.circuit=CurveCircuit::DvToHdr10Calibrated;
 receipt.circuit=session.circuit;
 video.output.lldv.reset();
 session.target.gamut=3;video.output.gamut=3;video.output.bits=10;
 assert(session.Read(receipt).state==SessionState::Presented);
 video.output.bits=8;
 assert(session.Read(receipt).state!=SessionState::Presented);
 video.output.bits=10;session.target.black=.6f;
 assert(session.Read(receipt).state!=SessionState::Presented);
 ++cache.generation;
 assert(session.Read(receipt).state==SessionState::Obsolete);
}
'''.replace("OBSOLETE", obsolete).replace("READ", read).replace(
            "MATCH_PROFILE", body(runtime,"bool ProfileRevisionMatches(")).replace(
            "INVALIDATE_PROFILE", body(runtime,"void Invalidate()")).replace(
            "REFRESH_PROFILE", body(runtime,"void RefreshProfile(")).replace(
            "INVALIDATE_ASSIGNMENTS", body(runtime,"void InvalidateAssignments(")).replace(
            "REFRESH_DEFAULTS", body(runtime,"void RefreshProfileDefaults("))
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            source, binary = root / "receipt.cpp", root / "receipt"
            source.write_text(program)
            compiled = subprocess.run(
                ["c++", "-std=c++20", "-Wall", "-Wextra", "-Werror", "-I", str(TREE / "xbmc"),
                 "-I", str(Path(os.environ.get("CB1_TEST_ENGINE", str(Path(__file__).resolve().parents[2] / "CB1"))) / "src"),
                 str(source), "-lpcre2-8", "-ltinyxml2", "-o", str(binary)], text=True, capture_output=True)
            self.assertEqual(compiled.returncode, 0, compiled.stderr)
            ran = subprocess.run([str(binary), str(root / "profiles.json")], text=True, capture_output=True)
            self.assertEqual(ran.returncode, 0, ran.stderr)
