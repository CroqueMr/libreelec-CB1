"""Exercise the actual GPU downscale/readback with a surfaceless Mesa GLES context."""
from pathlib import Path
import os
import subprocess
import tempfile
import unittest
from test_native_video_source import TREE, body


class StudioCapture(unittest.TestCase):
    def test_managed_capture_waits_for_matching_peak_attempt(self):
        capture = (TREE / "xbmc/rendering/capture/CaptureService.cpp").read_text()
        bridge = (TREE / "xbmc/cores/VideoPlayer/VideoRenderers/DVBridgeGLES.cpp").read_text()
        owner = (TREE / "xbmc/windowing/gbm/StudioManagedCapture.h").read_text()
        program = r'''
#include <cassert>
#include <chrono>
#include <cmath>
#include <cstdint>
#include <memory>
#include <mutex>
#include <vector>
#include <array>
enum { AVCOL_PRI_BT709=1, AVCOL_TRC_IEC61966_2_1=13, AVCOL_RANGE_JPEG=2 };
struct ImageColorMetadata { int primaries{},transfer{},range{}; };
namespace KODI::RENDERING::CAPTURE {
struct StudioVideoAnalyzer {
 using Clock=std::chrono::steady_clock;
 bool Active()const{return false;}
};
StudioVideoAnalyzer VideoAnalyzer(){return {};}
enum class CaptureState { PENDING, LATCHED, IN_FLIGHT, DONE, FAILED, CANCELLED };
enum class CaptureContent { COMPOSITE };
struct Spec { bool studio{true},studioPeak{true}; unsigned width{4},height{2};
 bool IsCompositeScreenshot()const{return !studio && !width && !height;} };
struct CaptureRequest { Spec spec; CaptureState state{CaptureState::LATCHED}; bool served{};
 uint64_t presentationGeneration{};std::chrono::steady_clock::time_point presentationDeadline{};
 bool PresentationExpired()const EXPIRED };
struct StudioFrameIdentity {
 unsigned picture{};
 uint64_t generation{42};
 bool Valid()const{return picture!=0;}
 bool operator==(const StudioFrameIdentity&)const=default;
};
struct StudioReferenceCarrier {bool pending{};};
struct CReadbackTransfer {bool Active() const {return false;}};
struct ReadbackBuffer {
 CReadbackTransfer* transfer{};
 std::unique_ptr<unsigned char[]> pixels;unsigned width{},height{};int stride{},format{};
 bool colorEncodingVerified{},studioSrgb{};
};
struct CHeapCapturePixels {
 explicit CHeapCapturePixels(std::unique_ptr<unsigned char[]> p):pixels(std::move(p)){}
 std::unique_ptr<unsigned char[]> pixels;
};
struct CaptureResult {
 std::shared_ptr<CHeapCapturePixels> pixels;
 unsigned width{},height{}; int stride{},format{};
 ImageColorMetadata color;
 bool colorEncodingVerified{},studioSrgb{};CaptureContent content{}; StudioFrameIdentity identity{};
 StudioReferenceCarrier referenceCarrier;float frameSourcePeakNits{-1},frameInputPeakNits{-1},frameOutputPeakNits{-1},screenshotPeakNits{};
 std::array<float,2> dynamicPeak{};
};
struct CCaptureService {
 std::mutex m_lock;
 std::vector<std::shared_ptr<CaptureRequest>> m_stack;
 std::shared_ptr<CaptureRequest> StudioPeakRequest() PEEK
 std::shared_ptr<CaptureRequest> ClaimPresentation() CLAIM
 CaptureState GetState(const CaptureRequest& request) const{return request.state;}
 bool AwaitPresentation(const std::shared_ptr<CaptureRequest>& request,uint64_t generation) AWAIT
 void Fail(const std::shared_ptr<CaptureRequest>& request){request->state=CaptureState::FAILED;}
 void FrameComplete() FRAME_COMPLETE
 auto Request(bool studio=true,bool peak=true){
   auto request=std::make_shared<CaptureRequest>();request->spec={studio,peak};
   m_stack.push_back(request);return request;
 }
};
}
using namespace KODI::RENDERING::CAPTURE;
struct CServiceBroker {static inline CCaptureService service; static auto* GetCaptureService(){return &service;}};
struct dvbridge_identity {uint64_t stream{},picture{},revision{};};
bool dvbridge_identity_equal(const dvbridge_identity* a,const dvbridge_identity* b) EQUAL
void dvbridge_renderer_begin_studio_peak(int,const dvbridge_identity*){}
void dvbridge_renderer_begin_studio_peak_for_domain(int,const dvbridge_identity*,bool){}
bool dvbridge_renderer_begin_studio_analyzer(int,const dvbridge_identity*){assert(false);return false;}
struct CDVBridgeGLES {
 int m_renderer{};dvbridge_identity m_pendingIdentity{1,1,1},m_studioPeakIdentity{};
 std::weak_ptr<CaptureRequest> m_studioPeakRequest;
 unsigned reads{},sourceReads{},peakReads{},outputReads{};
 bool gpuPreview{};
 std::vector<int> m_analyzerReceipts;
 double m_analyzerSeconds{};
 bool m_analyzerPending{};
 void CollectStudioAnalyzer(){assert(false);}
 void BeginStudioPeak(double pts,bool source=false) PREPARE
 std::shared_ptr<CaptureRequest> StudioPeakAttempt()const ATTEMPT
 StudioFrameIdentity StudioScreenshotIdentity()const{return {static_cast<unsigned>(m_pendingIdentity.picture)};}
 bool ReadScaledScreenshot(ReadbackBuffer& pixels,unsigned w,unsigned h,StudioReferenceCarrier*){
  assert(pixels.transfer);
  ++reads;pixels.pixels=std::make_unique<unsigned char[]>(w*h*4);
  pixels.width=w;pixels.height=h;pixels.stride=w*4;pixels.colorEncodingVerified=true;
  pixels.studioSrgb=gpuPreview;return true;
 }
 float StudioSourcePeak(){++sourceReads;return 280;}
 float ScreenshotPeakNits(){return 1000;}
 bool ReadScreenshot(ReadbackBuffer& pixels,bool video,unsigned w,unsigned h,StudioReferenceCarrier* deferred){
  assert(!video && !w && !h && deferred && pixels.transfer);
  pixels.pixels=std::make_unique<unsigned char[]>(32);
  pixels.width=8;pixels.height=1;pixels.stride=-32;deferred->pending=true;return true;
 }
 float StudioInputPeak(){++peakReads;return 250;}
 float StudioOutputPeak(){++outputReads;return 180;}
 std::array<float,2> StudioDynamicPeak(){return {275,1000};}
};
struct CWinSystemBase {};
bool UsesPresentedScreenshot(CWinSystemBase&){return true;}
ImageColorMetadata GetOutputColorMetadata(CWinSystemBase&){return {9,16,1};}
enum { LOGDEBUG };struct CLog{static void Log(auto...){}};
struct Owner {
 std::shared_ptr<CaptureRequest> m_request;
 CReadbackTransfer m_transfer;
 CaptureResult m_result;uint64_t m_sequence{};
 bool m_waitingTransfer{};
 void Poll() POLL_OWNER
 void Finish(bool accepted){
  if(accepted)m_request->state=CaptureState::DONE;
  else assert(m_request->state==CaptureState::CANCELLED);
  m_request.reset();m_result={};m_waitingTransfer=false;
 }
 void Begin(CWinSystemBase& window,CDVBridgeGLES& bridge,uint64_t sequence) BEGIN
};
int main(){
 auto& service=CServiceBroker::service;CDVBridgeGLES renderer;CWinSystemBase window;Owner owner;
 renderer.BeginStudioPeak(1.0); // Real async prepared frame predates the request.
 auto first=service.Request();
 owner.Begin(window,renderer,1);
 service.FrameComplete();
 assert(!owner.m_request && first->state==CaptureState::LATCHED && !renderer.reads && !renderer.peakReads);
 ++renderer.m_pendingIdentity.picture;renderer.BeginStudioPeak(1.0);
 owner.Begin(window,renderer,2);
 assert(owner.m_request==first && first->state==CaptureState::IN_FLIGHT && owner.m_sequence==2);
 assert(owner.m_result.identity.picture==2 && owner.m_result.frameSourcePeakNits==280 &&
        owner.m_result.frameInputPeakNits==250 &&
        owner.m_result.frameOutputPeakNits==180 && owner.m_result.dynamicPeak[0]==275 &&
        owner.m_result.dynamicPeak[1]==1000 && renderer.reads==1 &&
        renderer.sourceReads==1 && renderer.peakReads==1 && renderer.outputReads==1);
 assert(!owner.m_result.studioSrgb && owner.m_result.color.primaries==9);
 owner.Finish(true);
 // A new request must not claim the old sample even with exactly the same identity.
 auto second=service.Request();
 owner.Begin(window,renderer,3);
 service.FrameComplete();
 assert(!owner.m_request && second->state==CaptureState::LATCHED && renderer.peakReads==1);
 renderer.BeginStudioPeak(1.0);++renderer.m_pendingIdentity.revision;
 owner.Begin(window,renderer,4);
 assert(!owner.m_request && second->state==CaptureState::LATCHED && renderer.peakReads==1);
 renderer.BeginStudioPeak(1.0);owner.Begin(window,renderer,5);
 assert(owner.m_request==second && owner.m_sequence==5 && renderer.peakReads==2);
 owner.Finish(true);
 // First latched ordinary screenshot owns the capture service, even with a peak behind it.
 auto ordinary=service.Request(false,false),third=service.Request();third->state=CaptureState::PENDING;
 ++renderer.m_pendingIdentity.picture;renderer.BeginStudioPeak(1.0);owner.Begin(window,renderer,6);
 assert(!owner.m_request && third->state==CaptureState::PENDING && renderer.peakReads==2);
 ordinary->state=CaptureState::DONE;third->state=CaptureState::LATCHED;
 renderer.BeginStudioPeak(1.0);owner.Begin(window,renderer,7);
 assert(owner.m_request==third && renderer.peakReads==3);owner.Finish(true);
 // A regular Studio capture is independent from the peak request's attempt.
 renderer.gpuPreview=true;
 auto regular=service.Request(true,false);owner.Begin(window,renderer,8);
 assert(owner.m_request==regular && renderer.reads==4 && renderer.peakReads==3);
 assert(owner.m_result.frameSourcePeakNits==-1 && owner.m_result.frameInputPeakNits==-1 &&
        owner.m_result.frameOutputPeakNits==-1 && owner.m_result.dynamicPeak[1]==0 &&
        renderer.sourceReads==3 && renderer.outputReads==3);
 assert(owner.m_result.studioSrgb && owner.m_result.color.primaries==AVCOL_PRI_BT709 &&
        owner.m_result.color.transfer==AVCOL_TRC_IEC61966_2_1 && owner.m_result.color.range==AVCOL_RANGE_JPEG);
 owner.Finish(true);
 auto file=service.Request(false,false);
 file->spec.width=file->spec.height=0;
 assert(!service.AwaitPresentation(file,0));
 assert(service.AwaitPresentation(file,42));
 const auto deadline=file->presentationDeadline;
 service.FrameComplete();
 assert(file->state==CaptureState::LATCHED && !owner.m_request);
 file->served=false;
 assert(!service.AwaitPresentation(file,43));
 assert(service.AwaitPresentation(file,42) && file->presentationDeadline==deadline);
 file->served=false; // A KMS retry presents an already composed picture without another GUI tap.
 owner.Begin(window,renderer,9);
 assert(owner.m_request==file && file->state==CaptureState::IN_FLIGHT);
 assert(owner.m_result.width==8 && owner.m_result.stride==-32 && !owner.m_result.colorEncodingVerified);
 assert(owner.m_result.referenceCarrier.pending && owner.m_result.screenshotPeakNits==1000);
 assert(renderer.reads==4 && renderer.peakReads==3 && !service.ClaimPresentation());
 owner.Finish(true);
 auto late=service.Request(false,false);late->spec.width=late->spec.height=0;
 assert(service.AwaitPresentation(late,42));
 late->presentationDeadline=std::chrono::steady_clock::now()-std::chrono::seconds(1);
 assert(!service.ClaimPresentation() && !service.AwaitPresentation(late,42));
 late->state=CaptureState::FAILED;
 auto timedOut=service.Request(true,false);
 owner.Begin(window,renderer,10);assert(owner.m_request==timedOut);
 owner.m_waitingTransfer=true;
 timedOut->state=CaptureState::CANCELLED;
 owner.Poll();
 assert(!owner.m_request && !owner.m_waitingTransfer);
 auto next=service.Request(true,false);
 owner.Begin(window,renderer,11);assert(owner.m_request==next);
 owner.Finish(true);
}
'''
        policy = (Path(os.environ["CB1_TEST_ENGINE"]) / "src/dvbridge_policy.c").read_text()
        for marker, implementation in {
            "PEEK": body(capture, "CCaptureService::StudioPeakRequest()"),
            "CLAIM": body(capture, "CCaptureService::ClaimPresentation()"),
            "AWAIT": body(capture, "CCaptureService::AwaitPresentation("),
            "EXPIRED": body((TREE / "xbmc/rendering/capture/CaptureRequest.h").read_text(), "bool PresentationExpired()"),
            "FRAME_COMPLETE": body(capture, "void CCaptureService::FrameComplete()"),
            "EQUAL": body(policy, "bool dvbridge_identity_equal("),
            "PREPARE": body(bridge, "void CDVBridgeGLES::BeginStudioPeak("),
            "ATTEMPT": body(bridge, "CDVBridgeGLES::StudioPeakAttempt() const"),
            "BEGIN": body(owner, "void Begin("),
            "POLL_OWNER": body(owner, "void Poll("),
        }.items():
            program = program.replace(marker, implementation)
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            (root / "test.cpp").write_text(program)
            built = subprocess.run(["c++", "-std=c++20", str(root / "test.cpp"),
                "-o", str(root / "test")], capture_output=True, text=True)
            self.assertEqual(built.returncode, 0, built.stderr)
            ran = subprocess.run([str(root / "test")], capture_output=True, text=True)
            self.assertEqual(ran.returncode, 0, ran.stderr)

    def test_reduced_composite_readback(self):
        prefix = Path(os.environ["FFMPEG_TEST_PREFIX"]) / "include"
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            (root / "utils").mkdir()
            (root / "utils/log.h").write_text(
                 "enum { LOGWARNING }; struct CLog { template<typename... Args> "
                "static void LogF(Args...){} template<typename... Args> static void Log(Args...){} };")
            (root / "system_gl.h").write_text("#include <GLES3/gl3.h>")
            renderer = (TREE / "xbmc/cores/VideoPlayer/VideoRenderers/DVBridgeGLES.cpp").read_text()
            policy = (Path(os.environ["CB1_TEST_ENGINE"]) / "src/dvbridge_policy.h").read_text()
            (root / "bridge_impl.h").write_text(
                "static inline bool dvbridge_mode_native_reference(int mode)" +
                body(policy, "bool dvbridge_mode_native_reference(") +
                "\n" +
                "bool CDVBridgeGLES::ReadScaledScreenshot(ReadbackBuffer& out, unsigned width, unsigned height, StudioReferenceCarrier* deferred)" +
                body(renderer, "bool CDVBridgeGLES::ReadScaledScreenshot("))
            built = subprocess.run([
                "c++", "-std=c++20", "-DHAS_GLES=3", "-I" + str(root),
                "-I" + str(TREE / "xbmc"), "-I" + str(prefix),
                str(Path(__file__).with_name("test_studio_capture_offscreen.cpp")),
                str(TREE / "xbmc/rendering/capture/CaptureReadback.cpp"),
                str(TREE / "xbmc/rendering/capture/CaptureConvert.cpp"),
                "-L" + str(prefix.parent / "lib"), "-Wl,-rpath," + str(prefix.parent / "lib"),
                "-lswscale", "-lavutil",
                "-lEGL", "-lGLESv2", "-o", str(root / "test")],
                capture_output=True, text=True)
            self.assertEqual(built.returncode, 0, built.stderr)
            ran = subprocess.run([str(root / "test")], env=dict(os.environ,
                EGL_PLATFORM="surfaceless", LIBGL_ALWAYS_SOFTWARE="1", LD_LIBRARY_PATH=str(prefix.parent / "lib")), capture_output=True, text=True)
            self.assertEqual(ran.returncode, 0, ran.stderr)

    def test_composite_requests_use_bounded_readback(self):
        app = (TREE / "xbmc/application/Application.cpp").read_text()
        tap = body(app, "ServiceCaptureTaps(")
        self.assertIn("request->spec.width", tap)
        self.assertIn("request->spec.height", tap)
        self.assertIn("colorEncodingVerified", tap)
        bridge = (TREE / "xbmc/cores/VideoPlayer/VideoRenderers/DVBridgeGLES.cpp").read_text()
        bounded = body(bridge, "CDVBridgeGLES::ReadScaledScreenshot(")
        self.assertLess(bounded.index("dvbridge_mode_native_reference(m_effectiveMode)"), bounded.index("ReadScaledFramebufferRegion("))
        self.assertIn("RegradedNativeDV()", bounded)

    def test_studio_does_not_starve_existing_screenshots(self):
        source = (TREE / "xbmc/rendering/capture/CaptureService.cpp").read_text()
        implementation = body(source, "bool CCaptureService::LatchFrame()")
        claim = body(source, "CCaptureService::ClaimPresentation()")
        program = r"""
#include <vector>
#include <atomic>
#include <memory>
#include <mutex>
#include <cassert>
enum class CaptureState { PENDING, LATCHED, IN_FLIGHT, DONE, FAILED, CANCELLED };
enum class CaptureCadence { ONESHOT, CONTINUOUS };
struct Spec { CaptureCadence cadence; bool studio; };
struct CaptureRequest { Spec spec; CaptureState state{CaptureState::PENDING}; bool served{};
    unsigned presentationGeneration{}; bool expired{};
    bool PresentationExpired() const { return expired; } };
struct CCaptureService {
    std::atomic<bool> m_hasPending{false};
    std::vector<std::shared_ptr<CaptureRequest>> m_stack, m_pending;
    std::mutex m_lock;
    void Fail(const std::shared_ptr<CaptureRequest>& r){r->state=CaptureState::FAILED;}
    bool LatchFrame() BODY
    std::shared_ptr<CaptureRequest> ClaimPresentation() CLAIM
    auto submit(bool studio, CaptureCadence cadence = CaptureCadence::ONESHOT) {
        auto request = std::make_shared<CaptureRequest>();
        request->spec={cadence,studio};
        m_pending.push_back(request);m_hasPending.store(true);return request;
    }
};
int main(){
    CCaptureService svc;
    auto ordinary=svc.submit(false,CaptureCadence::CONTINUOUS);
    assert(svc.LatchFrame());
    auto studio=svc.submit(true);
    assert(!svc.LatchFrame()); // Studio cannot force frames over continuous capture.
    assert(ordinary->state==CaptureState::LATCHED && studio->state==CaptureState::PENDING);
    assert(!svc.ClaimPresentation());
    auto screenshot=svc.submit(false);
    assert(svc.LatchFrame());
    assert(screenshot->state==CaptureState::LATCHED);
    screenshot->state=CaptureState::CANCELLED;
    ordinary->state=CaptureState::CANCELLED;
    assert(svc.LatchFrame());
    assert(studio->state==CaptureState::LATCHED);
    assert(svc.ClaimPresentation()==studio);
    assert(!svc.LatchFrame()); // deferred native page owns the request
    auto next=svc.submit(false);
    assert(svc.LatchFrame() && next->state==CaptureState::LATCHED);
    assert(studio->state==CaptureState::IN_FLIGHT);
    next->state=studio->state=CaptureState::CANCELLED;
    assert(!svc.LatchFrame());
    auto old=svc.submit(false);
    assert(svc.LatchFrame());
    old->presentationGeneration=7;
    assert(svc.ClaimPresentation()==old);
    old->expired=true;
    auto after=svc.submit(true);
    assert(svc.LatchFrame() && old->state==CaptureState::FAILED);
    assert(svc.ClaimPresentation()==after);
}
""".replace("BODY", implementation).replace("CLAIM", claim)
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            (root / "test.cpp").write_text(program)
            built = subprocess.run(["c++", "-std=c++20", str(root / "test.cpp"),
                "-o", str(root / "test")], capture_output=True, text=True)
            self.assertEqual(built.returncode, 0, built.stderr)
            ran = subprocess.run([str(root / "test")], capture_output=True, text=True)
            self.assertEqual(ran.returncode, 0, ran.stderr)

    def test_native_page_receipt_owned_by_exact_submission(self):
        owner = (TREE / "xbmc/windowing/gbm/StudioManagedCapture.h").read_text()
        presented = body(owner, "void Presented(")
        complete = body(owner, "void CompletePage()")
        fixture = r"""
#include <cstdint>
#include <cassert>
#include <memory>
namespace KODI::RENDERING::CAPTURE {
struct StudioFrameIdentity {
    uint64_t generation,stream,picture,selectionRevision,profileId,profileRevision;
    bool operator==(const StudioFrameIdentity&) const = default;
};
}
using namespace KODI::RENDERING::CAPTURE;
struct Cache {
    uint64_t generation{42};
    uint64_t GetVideoProcessingGeneration(){return generation;}
};
struct CServiceBroker { static inline Cache cache; static Cache& GetDataCacheCore(){return cache;} };
namespace DVBRIDGE {
struct StreamTelemetry {
    struct Snapshot { struct {uint64_t stream,picture,selectionRevision,toneCurveId,toneCurveRevision;} output; };
    static inline Snapshot value{{9,11,3,77,5}};
    static Snapshot Read(){return value;}
};
}
enum { LOGDEBUG };
struct CLog { template<class...A>static void Log(A...){} };
struct Owner {
   std::shared_ptr<int> m_request{std::make_shared<int>(1)};
   struct {StudioFrameIdentity identity{42,9,11,3,77,5};} m_result;
   uint64_t m_sequence{6}; bool m_waitingPage{}, done{}, accepted{};
   void Finish(bool ok){done=true;accepted=ok&&m_result.identity.generation==CServiceBroker::cache.generation;m_request.reset();m_waitingPage=false;}
   void Presented(uint64_t sequence,bool accepted,bool pending=false) PRESENTED
   void CompletePage() COMPLETE
};
int main(){
    Owner a; a.Presented(5,true); assert(!a.done);
    a.Presented(6,true,true); assert(!a.done&&a.m_waitingPage);
    DVBRIDGE::StreamTelemetry::value.output.picture=12; // N+1 is prepared before retirement.
    a.CompletePage(); assert(a.done&&a.accepted);
    Owner b; b.Presented(6,true);assert(b.done&&!b.accepted);
    Owner c; c.Presented(6,false);assert(c.done&&!c.accepted);
    DVBRIDGE::StreamTelemetry::value.output.picture=11;
    Owner d; d.Presented(6,true,true);CServiceBroker::cache.generation=43;
    d.CompletePage();assert(d.done&&!d.accepted);
}
""".replace("PRESENTED", presented).replace("COMPLETE", complete)
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            (root / "test.cpp").write_text(fixture)
            built = subprocess.run(["c++", "-std=c++20", str(root / "test.cpp"),
                "-o", str(root / "test")], capture_output=True, text=True)
            self.assertEqual(built.returncode, 0, built.stderr)
            ran = subprocess.run([str(root / "test")], capture_output=True, text=True)
            self.assertEqual(ran.returncode, 0, ran.stderr)

    def test_managed_capture_refreshes_precise_accepted_receipt(self):
        source = (TREE / "xbmc/cores/VideoPlayer/DVDCodecs/Video/DVStreamTelemetry.h").read_text()
        implementation = body(source, "inline void DVBRIDGE::StreamTelemetry::PublishNativeInfo(")
        program = r"""
#include <tuple>
#include <chrono>
#include <cstdint>
#include <cassert>
struct Snapshot {
  struct {
    uint64_t stream{1}, picture{10}, revision{3}, selectionRevision{8};
    unsigned flags{1}, bits{8}, minimumLinkBits{};
    int effective{8}, reason{};
    uint32_t format{1};
    bool fallback{};
  } output;
};
struct Cache {
  unsigned publishes{};
  uint64_t picture{};
  bool SetVideoProcessingInfo(uint64_t generation, Snapshot source) {
    assert(generation==1);++publishes; picture=source.output.picture; return true;
  }
};
struct CServiceBroker { static inline Cache cache; static Cache& GetDataCacheCore(){return cache;} };
Snapshot NativeProcessingInfo(Snapshot source){return source;}
namespace DVBRIDGE {
struct StreamTelemetry {
  static inline Snapshot source;
  static auto Read(){return source;}
  static void PublishNativeInfo(uint64_t generation, bool force=false) BODY
};
}
int main(){
  using DVBRIDGE::StreamTelemetry;
  auto& cache=CServiceBroker::GetDataCacheCore();
  StreamTelemetry::PublishNativeInfo(1);
  assert(cache.picture==10 && cache.publishes==1);
  StreamTelemetry::source.output.picture=11;
  StreamTelemetry::PublishNativeInfo(1);
  assert(cache.picture==10 && cache.publishes==1); // ordinary summaries stay bounded
  StreamTelemetry::PublishNativeInfo(1,true);
  assert(cache.picture==11 && cache.publishes==2); // capture receipt must be exact
}
""".replace("BODY", implementation)
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            (root / "test.cpp").write_text(program)
            built = subprocess.run(["c++", "-std=c++20", str(root / "test.cpp"),
                "-o", str(root / "test")], capture_output=True, text=True)
            self.assertEqual(built.returncode, 0, built.stderr)
            ran = subprocess.run([str(root / "test")], capture_output=True, text=True)
            self.assertEqual(ran.returncode, 0, ran.stderr)

    def test_player_led_accepts_only_the_current_synchronous_capture(self):
        for backend in ("GL", "GLES"):
            source = (TREE / f"xbmc/windowing/gbm/WinSystemGbm{backend}Context.cpp").read_text()
            implementation = body(source, f"bool CWinSystemGbm{backend}Context::PresentPlayerLedFrame()")
            implementation = implementation[implementation.index("  auto frame = m_dvBridge->SubmitPlayerLed("):]
            program = r"""
#include <optional>
#include <utility>
#include <cstdint>
#include <cassert>
namespace DVBRIDGE {
struct StreamTelemetry {
  static inline unsigned forwards{};
  static void PublishNativeInfo(uint64_t generation, bool force=false) {
    assert(generation==42 && force);++forwards;
  }
};
}
struct Submission { uint64_t informationGeneration{42}; };
struct Frame { Submission submission; };
struct Bridge {
  bool submitted{true};
  std::optional<Frame> SubmitPlayerLed(bool accepted, Submission submission) {
    if(accepted && submitted)return Frame{submission};return std::nullopt;
  }
};
struct Drm { bool pending{};bool HasPendingCB1Page(){return pending;} };
struct Window {
  Bridge bridge;Bridge* m_dvBridge{&bridge};Drm drmState;
  bool m_studioCapturePending{},m_studioCaptureAccepted{};
  bool m_cb1FramePending{},m_cb1SourcePreparing{},m_dvFrame{},m_dvActivating{};
  std::optional<Frame> m_playerLedPage;
  double m_playerLedPagePts{},m_preparedSourcePts{};
  bool finish{true};
  unsigned confirms{};
  struct Managed { unsigned failures{}; void Finish(bool ok){if(!ok)++failures;} } m_managedStudio;
  bool FinishPlayerLedFrame(const Frame&,double){++confirms;return finish;}
  void CompleteDVOutputSurface(bool){}
  void RejectDVOutputSurface(){}
  void RejectPlayerLedSwitch(uint64_t,uint64_t){}
  bool Present(bool accepted){
    auto* drm=&drmState;
    Submission submission;
    uint64_t generation=42,selectionRevision=1;
    BODY
};
int main(){
  auto& forwards=DVBRIDGE::StreamTelemetry::forwards;
  Window ordinary;
  assert(ordinary.Present(true)&&ordinary.confirms==1);
  assert(!ordinary.m_studioCaptureAccepted&&!forwards);
  Window captured;captured.m_studioCapturePending=true;
  assert(captured.Present(true)&&captured.confirms==1);
  assert(captured.m_studioCaptureAccepted&&forwards==1);
  Window rejected;rejected.m_studioCapturePending=true;rejected.finish=false;
  assert(rejected.Present(true)&&rejected.confirms==1);
  assert(!rejected.m_studioCaptureAccepted&&forwards==1);
  Window delayed;delayed.m_studioCapturePending=true;delayed.drmState.pending=true;
  assert(delayed.Present(true)&&delayed.confirms==0&&delayed.m_playerLedPage.has_value());
  assert(!delayed.m_studioCaptureAccepted&&forwards==1);
}
""".replace("BODY", implementation)
            with self.subTest(backend=backend), tempfile.TemporaryDirectory() as directory:
                root = Path(directory)
                (root / "test.cpp").write_text(program)
                built = subprocess.run(["c++", "-std=c++20", str(root / "test.cpp"),
                    "-o", str(root / "test")], capture_output=True, text=True)
                self.assertEqual(built.returncode, 0, built.stderr)
                ran = subprocess.run([str(root / "test")], capture_output=True, text=True)
                self.assertEqual(ran.returncode, 0, ran.stderr)
