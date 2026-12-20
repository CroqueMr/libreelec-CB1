"""Run the native epoch hooks at the actual flush/reset/open boundaries."""
from pathlib import Path
import subprocess
import tempfile
import unittest
from test_native_video_source import TREE,body

class EpochBoundaryTests(unittest.TestCase):
    def test_decoder_internal_flush_and_reopen_invalidate_native_source(self):
        video=(TREE/'xbmc/cores/VideoPlayer/VideoPlayerVideo.cpp').read_text()
        for status,operation in (('VC_FLUSHED','Reset'),('VC_REOPEN','Reopen')):
            section=body(video,'if (decoderState == CDVDVideoCodec::'+status+')')
            boundary=section.split('m_pVideoCodec->'+operation+'();',1)[0]
            self.assertTrue('SetVideoProcessingGeneration(' in boundary,
                            status+' must invalidate source before replaying decoder input')

    def test_seek_admits_only_a_paired_replacement_and_keeps_old_decoder_on_failure(self):
        tree = TREE / 'xbmc/cores/VideoPlayer'
        codec = (tree / 'DVDCodecs/Video/DVDVideoCodecFFmpeg.cpp').read_text()
        reopen = body(codec, 'bool CDVDVideoCodecFFmpeg::ReprimeDVEnhancement(')
        device = codec[codec.index('if (!dvbridge_fel_device('):]
        device = device[:device.index('\n      }')]
        video = (tree / 'VideoPlayerVideo.cpp').read_text()
        flush = body(video, 'else if (pMsg->IsType(CDVDMsg::GENERAL_FLUSH))')
        hook = flush[flush.index('if (const auto revision ='):flush.index('#endif')]
        program = r'''
#include <cassert>
#include <cstdint>
#include <memory>
#include <functional>
#include <mutex>
#include <string_view>
enum class StreamHdrType { HDR_TYPE_DOLBYVISION, HDR_TYPE_HDR10PLUS };
struct Hints {
 struct { int dv_profile=7; bool el_present_flag=true; } dovi;
 bool preferHybridHDR10Plus{};
 StreamHdrType hdrType=StreamHdrType::HDR_TYPE_DOLBYVISION;
};
struct CDVDVideoCodec { virtual ~CDVDVideoCodec() = default; };
int opens{}, refused{}, published{};
bool canOpen{}, eligible=true, paired{};
namespace DVBRIDGE {
 enum class OutputMode {Disabled, Master};
 std::mutex& OutputSettingsMutex(){static std::mutex lock;return lock;}
 struct Selectors {OutputMode output=OutputMode::Disabled;} selectors;
 Selectors* activeOutputSelectors=&selectors;
 bool pendingCurveSwitch=false,expired=false;
 bool WantsNativeOutput(const Hints&) {return eligible;}
 uint64_t DVEnhancementReprimeRevision(uint64_t old) {return old==9 ? 4 : 0;}
 bool FinishCurveSwitch(uint64_t gen,uint64_t rev,bool ok) {
  assert(gen==10 && rev==4 && !ok);if(expired)return false;++refused;return true;
 }
 void FrameOutputSettings() {++published;}
}
constexpr int LOGINFO=0, LOGWARNING=1;
struct Cache {uint64_t gen=10; uint64_t GetVideoProcessingGeneration(){return gen;}} cache;
struct CServiceBroker {static Cache& GetDataCacheCore(){return cache;}};
struct CLog { static void Log(int,const char*,uint64_t,bool=false) {} };
struct CDVDVideoCodecFFmpeg : CDVDVideoCodec {
 Hints m_hints;
 int m_processInfo, m_options=76;
 struct Device {
  bool valid{};
  void reset(){valid=false;} Device& operator=(bool value){valid=value;return *this;}
  explicit operator bool() const{return valid;} int get(){return 1;}
 } m_dvFel;
 std::function<bool()> m_rejectDVDevice;
 bool m_dvNativeOutput=true,m_dvVideoWindow=true; uint64_t m_dvLayerEpoch=2;
 struct Queue {void clear(){}} m_dvPending;
 enum Return {VC_FATAL,VC_BUFFER,VC_PICTURE};
 std::string_view failure;
 Return bind(bool accepts, Return result) {
  failure={};
  auto reportFailure=[&](const char* reason){failure=reason;};
  struct Frames {int device_ref{};} frame;
  Frames* frames=&frame;
  auto dvbridge_fel_device=[&](int,int){return accepts;};
  struct Picture {void CopyRef(const Picture&){}} image;
  Picture* pVideoPicture=&image;Picture* base=&image;
  do { DEVICE_BINDING return result; } while(false);
  return VC_FATAL;
 }
 explicit CDVDVideoCodecFFmpeg(int info):m_processInfo(info){}
 void UpdateName() {}
 bool Open(Hints& hints,int options) {
  assert(m_processInfo==22 && options==76 && hints.dovi.dv_profile==7);
  ++opens;m_dvFel=paired;return canOpen;
 }
 static bool ReprimeDVEnhancement(std::unique_ptr<CDVDVideoCodec>& codec, std::function<bool()> rejectDevice) REOPEN
};
int main(){
 auto* initial=new CDVDVideoCodecFFmpeg(22);
 std::unique_ptr<CDVDVideoCodec> m_pVideoCodec(initial);
 auto flush=[&](uint64_t generation){HOOK};
 flush(9);assert(!opens && !refused);
 initial->m_hints.hdrType=StreamHdrType::HDR_TYPE_HDR10PLUS;
 flush(10);assert(!opens && refused==1);
 initial->m_hints.hdrType=StreamHdrType::HDR_TYPE_DOLBYVISION;
 eligible=false;flush(10);assert(!opens && refused==2);
 eligible=true;flush(10);assert(opens==1 && refused==3 && m_pVideoCodec.get()==initial);
 canOpen=true;flush(10);assert(opens==2 && refused==4 && m_pVideoCodec.get()==initial);
 paired=true;flush(10);assert(opens==3 && refused==4 && m_pVideoCodec.get()!=initial);
 flush(10);assert(opens==3 && refused==4 && published==4);
 auto& candidate=static_cast<CDVDVideoCodecFFmpeg&>(*m_pVideoCodec);
 cache.gen=11;assert(candidate.bind(false,candidate.VC_BUFFER)==candidate.VC_FATAL && refused==4);
 assert(candidate.failure=="decoder device rejected");
 cache.gen=10;assert(candidate.bind(false,candidate.VC_FATAL)==candidate.VC_FATAL && refused==4);
 assert(candidate.bind(false,candidate.VC_BUFFER)==candidate.VC_BUFFER && refused==5 && published==5);
 assert(candidate.failure.empty());
 assert(!candidate.m_dvFel && !candidate.m_dvNativeOutput && !candidate.m_rejectDVDevice);
 assert(!candidate.m_dvLayerEpoch && !candidate.m_dvVideoWindow);
 flush(10);
 auto& late=static_cast<CDVDVideoCodecFFmpeg&>(*m_pVideoCodec);
 DVBRIDGE::expired=true;
 DVBRIDGE::pendingCurveSwitch=true;
 assert(late.bind(false,late.VC_BUFFER)==late.VC_FATAL);
 DVBRIDGE::pendingCurveSwitch=false;
 assert(late.bind(false,late.VC_BUFFER)==late.VC_BUFFER && refused==5 && published==5);
 DVBRIDGE::expired=false;
 flush(10);
 auto& admitted=static_cast<CDVDVideoCodecFFmpeg&>(*m_pVideoCodec);
 assert(admitted.bind(true,admitted.VC_BUFFER)==admitted.VC_BUFFER && !admitted.m_rejectDVDevice);
 assert(admitted.failure.empty());
 assert(admitted.bind(false,admitted.VC_BUFFER)==admitted.VC_FATAL && refused==5);
 assert(admitted.failure=="decoder device rejected");
}
'''.replace('REOPEN', reopen).replace('HOOK', hook).replace('DEVICE_BINDING', device)
        with tempfile.TemporaryDirectory() as temporary:
            source = Path(temporary) / 'test.cpp'
            source.write_text(program)
            executable = source.with_suffix('')
            subprocess.run(['c++', '-std=c++20', str(source), '-o', str(executable)], check=True)
            subprocess.run([str(executable)], check=True)

    def test_decoder_tags_are_bound_before_output_and_invalidated_on_flush(self):
        video=(TREE/'xbmc/cores/VideoPlayer/VideoPlayerVideo.cpp').read_text()
        snippets=[]
        for marker in ('else if (pMsg->IsType(CDVDMsg::GENERAL_RESET))',
                       'else if (pMsg->IsType(CDVDMsg::GENERAL_FLUSH))'):
            section=video.split(marker,1)[1]
            snippet=section.split('const auto generation=',1)[1].split(';',1)[0]
            snippet='const auto generation='+snippet+';\n'+section.split('if (m_pVideoCodec)',1)[1].split(';',1)[0]+';'
            snippet=snippet.replace(' m_pVideoCodec->',' if (m_pVideoCodec) m_pVideoCodec->')
            snippets.append(snippet)
        open_hook=video.split('m_pVideoCodec = std::move(codec);',1)[1].split('m_hints = hint;',1)[0]
        setter=body((TREE/'xbmc/cores/VideoPlayer/DVDCodecs/Video/DVDVideoCodec.h').read_text(),'void SetVideoProcessingGeneration')
        decoder=(TREE/'xbmc/cores/VideoPlayer/DVDCodecs/Video/DVDVideoCodecFFmpeg.cpp').read_text()
        assignment=next(line for line in decoder.splitlines() if 'sourceInfo.informationGeneration =' in line)
        program=r'''
#include <cassert>
#include <cstdint>
struct Cache {uint64_t gen{}; uint64_t ResetVideoProcessingInfo() {return ++gen;} uint64_t GetVideoProcessingGeneration() {return gen;}} cache;
struct CServiceBroker {static Cache& GetDataCacheCore() {return cache;}};
struct Decoder {
 uint64_t m_videoProcessingGeneration{};
 uint64_t m_videoSourceSerial{};
 void SetVideoProcessingGeneration(uint64_t generation) SETTER
 uint64_t PictureTag() {struct {uint64_t informationGeneration;} sourceInfo; ASSIGNMENT return sourceInfo.informationGeneration;}
} decoder;
Decoder* m_pVideoCodec=&decoder;
void open() { OPEN }
void flush() { FLUSH }
void reset() { RESET }
int main() {
 open(); const auto old=decoder.PictureTag(); assert(old==cache.gen && old>0);
 const auto preparedTag=old;
 flush(); assert(decoder.PictureTag()==cache.gen && decoder.PictureTag()!=preparedTag);
 const auto postSeek=decoder.PictureTag(); reset(); assert(decoder.PictureTag()!=postSeek);
 open(); assert(decoder.PictureTag()==cache.gen && decoder.PictureTag()>postSeek);
}
'''.replace('SETTER',setter).replace('ASSIGNMENT',assignment).replace('OPEN',open_hook).replace('FLUSH',snippets[1]).replace('RESET',snippets[0])
        with tempfile.TemporaryDirectory() as temporary:
            root=Path(temporary); (root/'test.cpp').write_text(program)
            build=subprocess.run(['c++','-std=c++20',str(root/'test.cpp'),'-o',str(root/'test')],capture_output=True,text=True)
            self.assertEqual(build.returncode,0,build.stderr[-3000:])
            run=subprocess.run([str(root/'test')],capture_output=True,text=True)
            self.assertEqual(run.returncode,0,run.stderr)

if __name__=='__main__': unittest.main()
