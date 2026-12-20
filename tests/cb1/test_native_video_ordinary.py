"""Composited native video also publishes source information; idle GUI does not."""
from pathlib import Path
import os
import subprocess
import tempfile
import unittest
from test_native_curve_receipt import native_telemetry_declarations
from test_native_video_source import TREE,body

class OrdinaryTests(unittest.TestCase):
    def test_composited_native_video_has_source_bits(self):
        code=(TREE/'xbmc/windowing/gbm/WinSystemGbmGLESContext.cpp').read_text()
        snippet=code.split('DVBRIDGE::PlaybackNotification::OrdinaryOutputAccepted(committed);',1)[1].split('\n    }\n#endif',1)[0]
        methods=(TREE/'xbmc/cores/DataCacheCore.cpp').read_text()
        cache='\n'.join(signature+body(methods, signature) for signature in (
            'uint64_t CDataCacheCore::ResetVideoProcessingInfo()',
            'uint64_t CDataCacheCore::GetVideoProcessingGeneration()',
            'bool CDataCacheCore::SetVideoProcessingInfo(uint64_t generation, const VideoProcessingInfo& info)',
            'VideoProcessingInfo CDataCacheCore::GetVideoProcessingInfo()'))
        program=r'''
#include "VideoProcessingInfo.h"
#include "dvbridge_policy.h"
#include <cassert>
#include <mutex>
#include <memory>
#include <chrono>
NATIVE_TELEMETRY
struct VideoPicture;
struct CDataCacheCore {
 std::shared_ptr<const VideoPicture> m_presentedTestImage;
 uint64_t m_presentedCaptureSerial{};
 std::mutex m_videoPlayerSection; VideoProcessingInfo m_videoProcessingInfo;
 std::shared_ptr<void> m_videoSourceSideData;
 uint64_t m_videoProcessingGeneration{}; bool m_hasAVInfoChanges{};
 uint64_t ResetVideoProcessingInfo(); uint64_t GetVideoProcessingGeneration();
 bool SetVideoProcessingInfo(uint64_t generation,const VideoProcessingInfo& info);
 VideoProcessingInfo GetVideoProcessingInfo();
};
CACHE
struct CApplicationPlayer { bool IsPlayingVideo() const {return playing;} bool playing=true; };
CDataCacheCore cache; CApplicationPlayer player;
struct Components { template<class T> std::shared_ptr<T> GetComponent() {return std::shared_ptr<T>(&player,[](T*){});} };
struct CServiceBroker { static CDataCacheCore& GetDataCacheCore() {return cache;}
 static Components GetAppComponents() {return {};} };
struct DRM {bool accepted=true,hdr10plus=false; bool LastPageAccepted() const {return accepted;}
 bool HDR10PlusActive() const {return hdr10plus;}};
namespace KODI::UTILS {enum class Eotf {TRADITIONAL_SDR,PQ,HLG};}
auto signal=KODI::UTILS::Eotf::TRADITIONAL_SDR;
auto GetEotf(){return signal;}
bool IsNativeSDRVideo() {return true;}
bool wideSDRCommitted{};
bool NativeSDRBT2020Committed() {return wideSDRCommitted;}
namespace DVBRIDGE {
 uint64_t decodedGeneration{};
 struct StreamTelemetry {static VideoProcessingInfo Read() {VideoProcessingInfo info; info.informationGeneration=decodedGeneration; info.sourceBits=8; return info;}};
 VideoProcessingInfo NativeProcessingInfo(VideoProcessingInfo info) {return info;}
}
void present(DRM* drm,bool videoLayer) { const bool committed=drm->accepted; const int nativeHDR10PlusFallback=0; const bool m_studioCapturePending=false; SNIPPET }
int main() {
 DRM drm; DVBRIDGE::decodedGeneration=cache.ResetVideoProcessingInfo();
 present(&drm,false); assert(cache.GetVideoProcessingInfo().sourceBits==8);
 assert(cache.GetVideoProcessingInfo().outputType==VideoOutputType::SDR);
 assert(cache.GetVideoProcessingInfo().output.gamut==DVBRIDGE_GAMUT_BT709);
 wideSDRCommitted=true; drm.accepted=false; present(&drm,false);
 assert(cache.GetVideoProcessingInfo().output.gamut==DVBRIDGE_GAMUT_BT709);
 drm.accepted=true; present(&drm,false);
 assert(cache.GetVideoProcessingInfo().output.gamut==DVBRIDGE_GAMUT_BT2020);
 drm.hdr10plus=true; present(&drm,false);
 assert(cache.GetVideoProcessingInfo().outputType==VideoOutputType::HDR10Plus);
 assert(cache.GetVideoProcessingInfo().output.gamut==DVBRIDGE_GAMUT_UNSET);
 drm.hdr10plus=false; present(&drm,false);
 assert(cache.GetVideoProcessingInfo().outputType==VideoOutputType::SDR);
 // A lab-off HDR10+ receipt observes the actual ordinary HDR10/SDR fallback.
 using Circuit=CB1::ToneCurves::CurveCircuit;
 m_nativeCurveAccepted.emplace();
 auto& frame=*m_nativeCurveAccepted;
 frame.generation=cache.GetVideoProcessingGeneration();frame.circuit=Circuit::Hdr10PlusNative;
 signal=KODI::UTILS::Eotf::PQ;present(&drm,false);
 auto observed=cache.GetVideoProcessingInfo();
 assert(observed.outputType==VideoOutputType::HDR10 &&
        observed.output.nativeCurveCircuit==static_cast<int>(Circuit::Hdr10PlusNative) &&
        !observed.output.toneCurveRevision);
 signal=KODI::UTILS::Eotf::TRADITIONAL_SDR;present(&drm,false);
 observed=cache.GetVideoProcessingInfo();
 assert(observed.outputType==VideoOutputType::SDR &&
        observed.output.nativeCurveCircuit==static_cast<int>(Circuit::Hdr10PlusNative));
 // Private editing still requires an actual HDR10+ output, even for an identity profile.
 lab=true;present(&drm,false);
 assert(cache.GetVideoProcessingInfo().output.nativeCurveCircuit==-1);
 lab=false;frame.curveId=42;frame.profileRevision=7;present(&drm,false);
 assert(cache.GetVideoProcessingInfo().output.nativeCurveCircuit==-1);
 lab=true;drm.hdr10plus=true;present(&drm,false);
 assert(cache.GetVideoProcessingInfo().outputType==VideoOutputType::HDR10Plus &&
        cache.GetVideoProcessingInfo().output.toneCurveRevision==7);
 lab=false;drm.hdr10plus=false;m_nativeCurveAccepted.reset();
 cache.ResetVideoProcessingInfo(); player.playing=false;
 present(&drm,false); assert(cache.GetVideoProcessingInfo().sourceBits==0);
 player.playing=true; drm.accepted=false;
 present(&drm,true); assert(cache.GetVideoProcessingInfo().sourceBits==0);
}
'''.replace('NATIVE_TELEMETRY', native_telemetry_declarations()).replace('CACHE',cache).replace('SNIPPET',snippet)
        with tempfile.TemporaryDirectory() as temporary:
            root=Path(temporary); (root/'test.cpp').write_text(program)
            policy=Path(os.environ.get('CB1_TEST_ENGINE', str(Path(__file__).resolve().parents[2]/'CB1')))/'src'
            build=subprocess.run(['c++','-std=c++20','-I'+str(TREE/'xbmc/cores'),'-I'+str(policy),str(root/'test.cpp'),'-o',str(root/'test')],capture_output=True,text=True)
            self.assertEqual(build.returncode,0,build.stderr)
            run=subprocess.run([str(root/'test')],capture_output=True,text=True)
            self.assertEqual(run.returncode,0,run.stderr)

if __name__=='__main__': unittest.main()
