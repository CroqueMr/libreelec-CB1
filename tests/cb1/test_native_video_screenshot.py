"""Exercise the native video screenshot tap with a packed carrier and a logical readback."""
from pathlib import Path
import os
import subprocess
import tempfile
import unittest

from test_native_video_source import TREE, body


class NativeVideoScreenshot(unittest.TestCase):
    def test_unscaled_logical_capture(self):
        xbmc = TREE / 'xbmc'
        blit = (xbmc / 'rendering/capture/CaptureBlit.cpp').read_text()
        renderer = (xbmc / 'cores/VideoPlayer/VideoRenderers/RenderManager.cpp').read_text()
        loop = body(renderer, 'void CRenderManager::ServiceVideoCaptures()')
        loop = loop[loop.rindex('for (const auto& request : requests)'):-1]
        bridge = (xbmc / 'cores/VideoPlayer/VideoRenderers/DVBridgeGLES.cpp').read_text()
        window = (xbmc / 'windowing/gbm/WinSystemGbmGLESContext.cpp').read_text()
        prepare = body(window, 'bool CWinSystemGbmGLESContext::RenderDVBridge(')
        refresh = prepare[prepare.index('  const bool studioCapture ='):prepare.index('  const bool guiAvailable')]
        refresh = refresh.replace('  const auto capturePlayer = CServiceBroker::GetAppComponents().GetComponent<CApplicationPlayer>();\n', '')
        reader = body(window, 'bool CWinSystemGbmGLESContext::ReadDVBridgeScreenshot(')
        dispatch = reader[reader.rindex('  }') + 3:-1]
        colors = body((xbmc / 'rendering/capture/CaptureMetadata.cpp').read_text(),
                      'ImageColorMetadata GetOutputColorMetadata(')
        parts = [r'''
#include "rendering/capture/CaptureReadback.h"
#include "rendering/capture/CapturePixels.h"
#include "dvbridge_metadata_bounds.h"
#include "dvbridge_policy.h"
#include "cores/VideoPlayer/DVDCodecs/Video/DVMetadataBuffer.h"
extern "C" {
#include <libavutil/imgutils.h>
#include <libavutil/mem.h>
}
#include <algorithm>
#include <cassert>
#include <cmath>
#include <memory>
#include <vector>
using namespace KODI::RENDERING::CAPTURE;
struct CRect { float x1,y1,x2,y2; float Width() const{return x2-x1;} float Height() const{return y2-y1;} };
static int outputWidth=5;
struct CGraphicContext { int GetWidth() const{return outputWidth;} int GetHeight() const{return 4;} };
namespace KODI::UTILS { enum class Colorimetry { BT709, BT2020_RGB, BT2020_YCC, BT2020_CYCC }; enum class Eotf { SDR, PQ, HLG }; }
struct ImageColorMetadata { AVColorPrimaries primaries{}; AVColorTransferCharacteristic transfer{}; AVColorRange range{}; };
struct Window { CGraphicContext gfx;
  KODI::UTILS::Eotf eotf=KODI::UTILS::Eotf::PQ;
  auto GetEotf() const {return eotf;}
  auto GetColorimetry() const {return eotf==KODI::UTILS::Eotf::PQ ? KODI::UTILS::Colorimetry::BT2020_RGB : KODI::UTILS::Colorimetry::BT709;}
  bool UseLimitedColor() const {return true;}
 CGraphicContext& GetGfxContext(){return gfx;} };
struct CServiceBroker { static Window* GetWinSystem(){static Window w; return &w;} };
namespace MathUtils { int round_int(float v){return std::lround(v);} }
enum class CaptureCadence { ONESHOT, CONTINUOUS };
enum class CaptureFormat { NATIVE, BGRA8 }; enum class CaptureContent { VIDEO, COMPOSITE, BOTH };
struct CaptureSpec { unsigned width=0,height=0; CaptureFormat format=CaptureFormat::NATIVE; CaptureCadence cadence=CaptureCadence::ONESHOT; CaptureContent content=CaptureContent::VIDEO; bool studio=false; bool deferReferenceCarrier=false;
 bool IsCompositeScreenshot() const FILE_SPEC };
struct StudioReferenceCarrier {bool pending=false; unsigned cropX{},cropY{},cropWidth{},cropHeight{};};
struct CaptureResult {
  std::shared_ptr<ICapturePixels> pixels; unsigned width=0,height=0; int stride=0;
  AVPixelFormat format=AV_PIX_FMT_NONE; ImageColorMetadata color; int displayMetadata=0, lightMetadata=0;
  bool hasDisplayMetadata=false, hasLightMetadata=false; CaptureContent content=CaptureContent::VIDEO;
  bool colorEncodingVerified=true; StudioReferenceCarrier referenceCarrier;
};

constexpr auto HDR10=DVBRIDGE_MODE_HDR10_BASIC, SDR=DVBRIDGE_MODE_SDR,
               PLAYER_LED=DVBRIDGE_MODE_PLAYER_LED, ENHANCED=DVBRIDGE_MODE_ENHANCED_DV;
static dvbridge_mode mode=DVBRIDGE_MODE_MASTER_REFERENCE;
static bool logical=true, masterIPT=false, valid=true, bottom=true;
static CDVMetadataBuffer metadata;
struct CDVBridgeGLES {
  unsigned invalidations=0;
  void InvalidateScreenshot() { ++invalidations; }
  bool UsesMasterSourceCarrier() const {return UsesMasterSourceCarrier(mode,masterIPT,metadata);}
  float ScreenshotPeakNits() const { return 1000; }
  bool ReadScreenshot(ReadbackBuffer& b, bool videoOnly,unsigned,unsigned,StudioReferenceCarrier* deferred);
  static bool UsesMasterSourceCarrier(dvbridge_mode mode,bool masterIPT,const CDVMetadataBuffer& metadata) CARRIER
};
static unsigned bufferWidth=5; static int pitch=48;
static unsigned decodeReads=0, ordinaryReads=0;
namespace KODI::WINDOWING::GBM {
bool HasDVBridgeScreenshot(Window&){return logical;}
bool IsDVBridgeScreenshotSDR(Window&){return mode==SDR;}
bool ReadDVBridgeScreenshot(Window&, ReadbackBuffer& out, bool videoOnly=false, StudioReferenceCarrier* deferred=nullptr){
  CDVBridgeGLES bridge;auto* m_dvBridge=&bridge;
  bool m_hdrConversion=mode==HDR10 || mode==SDR;
  DISPATCH
}
}
bool CDVBridgeGLES::ReadScreenshot(ReadbackBuffer& b, bool videoOnly,unsigned,unsigned,StudioReferenceCarrier* deferred){
  assert(videoOnly);
  ++decodeReads;
  if(!valid)return false;
  if(deferred){
    deferred->pending=true;b.width=bufferWidth;b.height=4;b.stride=-int(bufferWidth*4);
    b.format=AV_PIX_FMT_RGBA;b.colorEncodingVerified=false;
    b.pixels=std::make_unique<uint8_t[]>(bufferWidth*4*4);return true;
  }
  b.width=bufferWidth; b.height=4; b.stride=bottom?-pitch:pitch; b.format=AV_PIX_FMT_RGBA64LE;
  b.pixels=std::make_unique<uint8_t[]>(192);
  for(int y=0;y<4;++y) for(int x=0;x<5;++x) b.pixels[(bottom?3-y:y)*48+x*8]=10*y+x;
  return true;
}
ImageColorMetadata GetOutputColorMetadata(Window& winSystem) COLORS
class CCaptureBlit {
public:
  bool Capture(const CRect&,const CaptureSpec&,CaptureResult&);
  bool Blit(const CRect&,unsigned,unsigned,CaptureFormat){++ordinaryReads;return true;}
  bool Read(CaptureResult& out){out.format=AV_PIX_FMT_RGBA;return true;}
};
struct Request {CaptureSpec spec;};
static bool fresh(const CaptureSpec& spec, bool paused=false) {
  Request item{spec};
  struct {
    Request* r;
    std::vector<Request*> TakeActive(CaptureContent c) const {
      return r->spec.content==c || r->spec.content==CaptureContent::BOTH ?
          std::vector<Request*>{r} : std::vector<Request*>{};
    }
  } registry{&item};
  auto* capture=&registry;
  CDVBridgeGLES renderer; auto* m_dvBridge=&renderer;
  struct {struct {dvbridge_mode mode;} policy;} m_dvSelection{{mode}};
  struct { bool masterIPT; } preferences{masterIPT};
  const auto compositeRequests=capture->TakeActive(CaptureContent::COMPOSITE);
  struct Player {bool paused;bool IsPausedPlayback()const{return paused;}} player{paused};
  auto* capturePlayer=&player;
  const bool m_sdrConversion=mode==SDR,m_hdrConversion=mode==HDR10 || m_sdrConversion;
  const auto UsesPresentedScreenshot=[&](){return mode==SDR || mode==ENHANCED;};
  REFRESH
  if(m_hdrConversion && spec.content==CaptureContent::VIDEO && spec.width==0 && spec.height==0 &&
     spec.format==CaptureFormat::NATIVE && spec.cadence==CaptureCadence::ONESHOT) assert(capturing==!m_sdrConversion);
  return renderer.invalidations!=0;
}
struct Service {
  bool success=false, failed=false; CaptureResult last;
  void Complete(Request*,CaptureResult r){success=true;last=std::move(r);}
  void Fail(Request*){failed=true;}
};
'''.replace('CARRIER',body(bridge,'bool CDVBridgeGLES::UsesMasterSourceCarrier(')).replace('REFRESH',refresh).replace('COLORS',colors).replace('DISPATCH',dispatch)]
        fill = blit.index('void FillResult(')
        parts += [blit[blit.index('bool ClampToOutput('):fill],
                  blit[fill:blit.index('} // namespace', fill)],
                  'bool CCaptureBlit::Capture(const CRect& visible, const CaptureSpec& spec,'
                  ' CaptureResult& result)' + body(blit, 'bool CCaptureBlit::Capture(')]
        parts += [r'''
static Service run(CaptureSpec spec, CRect visible) {
  CCaptureBlit blit; auto* m_captureBlit=&blit; Service service;auto* captureService=&service;
  Request item{spec}; std::vector<Request*> requests{&item}; CaptureResult m_picture;
  m_picture.hasDisplayMetadata=m_picture.hasLightMetadata=true;
''', loop, r'''
  return service;
}
int main() {
  CRect crop{0.6f,0.6f,3.4f,2.7f};
  for(bool flip : {false,true}) {
    bottom=flip;
    auto r=run({},crop);
    assert(r.success && r.last.format==AV_PIX_FMT_RGBA64LE && !ordinaryReads);
    assert(r.last.width==2 && r.last.height==2 && r.last.stride==(bottom?-48:48));
    auto row=CaptureSrcRow0(r.last.pixels->Lock(),r.last.stride,r.last.height);
    assert(row[0]==11 && row[8]==12 && row[r.last.stride]==21 && row[r.last.stride+8]==22);
  }
  auto full=run({},{-2,-2,7,7}); assert(full.success && full.last.width==5 && full.last.height==4);
  CaptureSpec deferred;deferred.deferReferenceCarrier=true;
  bufferWidth=outputWidth=6;
  auto owned=run(deferred,crop);
  assert(owned.success && owned.last.referenceCarrier.pending && !owned.last.colorEncodingVerified);
  assert(owned.last.width==6 && owned.last.height==4 && owned.last.stride==-24);
  assert(owned.last.referenceCarrier.cropX==1 && owned.last.referenceCarrier.cropY==1 &&
         owned.last.referenceCarrier.cropWidth==2 && owned.last.referenceCarrier.cropHeight==2);
  bufferWidth=outputWidth=5;

  assert(!run({},{2,1,2,3}).success && !ordinaryReads);
  valid=false; assert(run({},crop).failed && !ordinaryReads);
  CaptureSpec both; both.content=CaptureContent::BOTH;
  auto partial=run(both,crop);
  assert(!partial.success && !partial.failed); // The composite tap can still serve this request.
  valid=true; bufferWidth=4; assert(!run({},crop).success && !ordinaryReads); bufferWidth=5;
  pitch=8; assert(!run({},crop).success && !ordinaryReads); pitch=48;
  assert(run({2,3,CaptureFormat::NATIVE},crop).last.format==AV_PIX_FMT_RGBA);
  assert(run({0,0,CaptureFormat::BGRA8},crop).last.format==AV_PIX_FMT_RGBA);
  assert(run({0,0,CaptureFormat::NATIVE,CaptureCadence::CONTINUOUS},crop).last.format==AV_PIX_FMT_RGBA);
  assert(fresh({}) && !fresh({2,3,CaptureFormat::NATIVE}) &&
         !fresh({0,0,CaptureFormat::BGRA8}) && !fresh({0,0,CaptureFormat::NATIVE,CaptureCadence::CONTINUOUS}));
  mode=DVBRIDGE_MODE_REFERENCE_COMPACT;
  assert(fresh({}) && !fresh({2,3,CaptureFormat::NATIVE}));
  assert(run({},crop).last.format==AV_PIX_FMT_RGBA64LE && ordinaryReads==3);
  for (auto other : {PLAYER_LED,ENHANCED}) {
    mode=other; auto single=run({},crop);
    assert(single.failed && !single.success && !fresh({}));
    auto pair=run(both,crop); assert(!pair.failed && !pair.success);
  }
  for(auto conversion : {HDR10,SDR}) {
    mode=conversion; assert(fresh({})); auto single=run({},crop);
    assert(single.success && single.last.format==AV_PIX_FMT_RGBA64LE);
    assert(single.last.color.primaries==(mode==SDR ? AVCOL_PRI_BT709 : AVCOL_PRI_BT2020));
    assert(single.last.color.transfer==(mode==SDR ? AVCOL_TRC_IEC61966_2_1 : AVCOL_TRC_SMPTE2084));
    assert(single.last.color.range==AVCOL_RANGE_JPEG && !single.last.hasDisplayMetadata && !single.last.hasLightMetadata);
  }
  CaptureSpec studio;studio.studio=true;studio.content=CaptureContent::COMPOSITE;
  auto file=studio;file.studio=false;file.deferReferenceCarrier=true;
  for(auto managed:{SDR,ENHANCED}){
    mode=managed;
    assert(file.IsCompositeScreenshot() && fresh(file,true) && !fresh(file,false));
    for(auto content:{CaptureContent::VIDEO,CaptureContent::BOTH}){
      auto other=file;other.content=content;assert(!other.IsCompositeScreenshot());
    }
    auto scaled=file;scaled.width=640;assert(!scaled.IsCompositeScreenshot());
    auto background=file;background.studio=true;assert(!background.IsCompositeScreenshot());
  }
  for(auto managed:{DVBRIDGE_MODE_MASTER_REFERENCE,DVBRIDGE_MODE_REFERENCE_COMPACT,HDR10,SDR,PLAYER_LED,ENHANCED}){
    mode=managed;
    assert(fresh(studio,true));   // Paused managed image must be prepared for this request.
    assert(!fresh(studio,false)); // Playing films must retain their normal cadence.
  }
  mode=DVBRIDGE_MODE_MASTER_REFERENCE; masterIPT=true;
  size_t size=0; auto* source=av_dovi_metadata_alloc(&size); assert(source);
  auto* color=av_dovi_get_color(source);
  color->signal_color_space=0; // YCC was converted to a different IPT carrier.
  assert(metadata.Assign(reinterpret_cast<const uint8_t*>(source),size));
  assert(!fresh({}) && run({},crop).failed);
  partial=run(both,crop); assert(!partial.success && !partial.failed);
  mode=DVBRIDGE_MODE_REFERENCE_COMPACT;
  assert(fresh({}) && run({},crop).last.format==AV_PIX_FMT_RGBA64LE);
  mode=DVBRIDGE_MODE_MASTER_REFERENCE;
  color->signal_color_space=2; // An authored P5 IPT carrier stays in its source encoding.
  assert(metadata.Assign(reinterpret_cast<const uint8_t*>(source),size));
  assert(fresh({}) && run({},crop).last.format==AV_PIX_FMT_RGBA64LE);
  av_free(source);
  assert(ordinaryReads==3);
  logical=false; auto pass=run({},crop);
  assert(pass.success && pass.last.format==AV_PIX_FMT_RGBA && pass.last.color.transfer==AVCOL_TRC_SMPTE2084 && pass.last.color.range==AVCOL_RANGE_MPEG);
  CServiceBroker::GetWinSystem()->eotf=KODI::UTILS::Eotf::SDR;
  pass=run({},crop);
  assert(pass.success && pass.last.format==AV_PIX_FMT_RGBA && pass.last.color.transfer==AVCOL_TRC_IEC61966_2_1 && pass.last.color.range==AVCOL_RANGE_MPEG);
  assert(pass.last.hasDisplayMetadata && pass.last.hasLightMetadata && ordinaryReads==5);
}
''']
        prefix = Path(os.environ['FFMPEG_TEST_PREFIX'])
        engine = Path(os.environ.get('CB1_TEST_ENGINE', str(Path(__file__).resolve().parents[2]/'CB1')))
        with tempfile.TemporaryDirectory() as tmp:
            program = Path(tmp) / 'capture.cpp'
            spec = body((xbmc / 'rendering/capture/CaptureTypes.h').read_text(), 'bool IsCompositeScreenshot()')
            program.write_text('\n'.join(parts).replace('FILE_SPEC', spec))
            binary = Path(tmp) / 'capture'
            subprocess.run(['c++', '-std=c++20', '-DHAVE_DVBRIDGE', '-I'+str(xbmc),
                            '-I'+str(prefix/'include'), '-I'+str(engine/'src'), str(program), '-L'+str(prefix/'lib'),
                            '-lavutil', '-o', str(binary)], check=True)
            subprocess.run([str(binary)], check=True,
                           env=dict(os.environ, LD_LIBRARY_PATH=str(prefix/'lib')))

    def test_composite_peak_comes_from_the_captured_circuit(self):
        xbmc = TREE / 'xbmc'
        bridge = (xbmc / 'cores/VideoPlayer/VideoRenderers/DVBridgeGLES.cpp').read_text()
        peak = body(bridge, 'float CDVBridgeGLES::ScreenshotPeakNits() const')
        source = r'''
#include <cassert>
extern "C" {
#include <libavutil/dovi_meta.h>
#include <libavutil/mem.h>
}
constexpr int DVBRIDGE_MODE_SDR=7,PL_HDR_PQ=1,PL_HDR_NITS=2;
float pl_hdr_rescale(int from,int to,float pq) {
  assert(from==PL_HDR_PQ && to==PL_HDR_NITS && pq>0 && pq<=1);
  return 4000; // verify the source mastering PQ is passed to the existing converter
}
struct CDVBridgeGLES {
  int m_effectiveMode=0;
  bool m_playerLed=false, m_hdr10=false, m_pendingExpansion=false;
  unsigned m_pendingCurveRevision=0;
  float m_pendingCurveTarget=0;
  struct { struct { float peak_nits=600; } tv; } m_playerLedPolicy;
  struct Output { struct { struct { float max_luma=800; } hdr; } nominal_target; } output;
  const Output* mapped=nullptr;
  const Output* HDR10Output() const { return mapped; }
  struct Session { struct { struct { float max_luma=1600; } hdr; } target; } session;
  const Session* m_hdr10Session=nullptr;
  struct SourceInfo { unsigned maxCLL=0; double maxLuma=0; } m_pendingSourceInfo;
  struct { const AVDOVIMetadata* data=nullptr; const void* Data() const { return data; } } m_pendingMetadata;
  float ScreenshotPeakNits() const PEAK
};
int main(){
  CDVBridgeGLES bridge;
  assert(bridge.ScreenshotPeakNits()==1000);
  bridge.m_pendingSourceInfo={2000,4000};assert(bridge.ScreenshotPeakNits()==2000);
  bridge.m_pendingSourceInfo={0,4000};assert(bridge.ScreenshotPeakNits()==4000);
  size_t size=0;auto* rpu=av_dovi_metadata_alloc(&size);assert(rpu);
  rpu->num_ext_blocks=1;
  auto* l6=av_dovi_get_ext(rpu,0);
  l6->level=6;l6->l6.max_cll=1000;l6->l6.max_luminance=4000;
  bridge.m_pendingMetadata.data=rpu;
  assert(bridge.ScreenshotPeakNits()==1000);
  l6->l6.max_cll=0;
  assert(bridge.ScreenshotPeakNits()==4000);
  bridge.mapped=&bridge.output;assert(bridge.ScreenshotPeakNits()==800);
  bridge.mapped=nullptr;bridge.m_hdr10=true;bridge.m_hdr10Session=&bridge.session;
  assert(bridge.ScreenshotPeakNits()==1600);
  bridge.m_pendingCurveRevision=1;bridge.m_pendingCurveTarget=1200;
  assert(bridge.ScreenshotPeakNits()==1200);
  bridge.m_playerLed=true;assert(bridge.ScreenshotPeakNits()==600);
  bridge.m_effectiveMode=DVBRIDGE_MODE_SDR;assert(bridge.ScreenshotPeakNits()==0);
  bridge.m_effectiveMode=0;bridge.m_playerLed=false;bridge.m_pendingCurveRevision=0;
  bridge.m_hdr10=false;bridge.m_pendingSourceInfo={0,0};l6->l6.max_luminance=0;
  av_dovi_get_color(rpu)->source_max_pq=3696;
  assert(bridge.ScreenshotPeakNits()==4000);
  av_free(rpu);
}
'''.replace('PEAK', peak)
        prefix = Path(os.environ['FFMPEG_TEST_PREFIX'])
        with tempfile.TemporaryDirectory() as tmp:
            program = Path(tmp) / 'peak.cpp'
            program.write_text(source)
            binary = Path(tmp) / 'peak'
            subprocess.run(['c++', '-std=c++20', '-I'+str(prefix/'include'), str(program),
                            '-L'+str(prefix/'lib'), '-lavutil', '-o', str(binary)], check=True)
            subprocess.run([str(binary)], check=True,
                           env=dict(os.environ, LD_LIBRARY_PATH=str(prefix/'lib')))
