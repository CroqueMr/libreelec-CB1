"""Studio carrier conversion must preserve pixels and run after presentation."""
import os
from pathlib import Path
import subprocess
import tempfile
import unittest
from test_native_video_source import TREE, body


class StudioCarrierWorker(unittest.TestCase):
    def test_reference_carrier_decode_runs_on_capture_consumer(self):
        managed = (TREE / 'xbmc/windowing/gbm/StudioManagedCapture.h').read_text()
        begin = body(managed, 'void Begin(')
        self.assertIn('&m_result.referenceCarrier', begin)
        self.assertNotIn('DecodeReferenceScreenshot', begin)
        worker = body((TREE / 'xbmc/rendering/capture/CaptureService.cpp').read_text(),
                      'CCaptureService::CaptureStudio(')
        self.assertLess(worker.index('handle->Wait'), worker.index('DecodeStudioReferenceCarrier'))
        self.assertLess(worker.index('DecodeStudioReferenceCarrier'), worker.index('CaptureToDisplaySDR'))
        self.assertIn('result.colorEncodingVerified', worker)

    def test_deferred_decode_is_bit_exact_and_keeps_frame_identity(self):
        program = r'''
#include "rendering/capture/StudioReferenceCarrier.h"
#include <cassert>
#include <cstring>
#include <vector>
using namespace KODI::RENDERING::CAPTURE;
int main() {
  for (auto format : {AV_PIX_FMT_RGBA, AV_PIX_FMT_BGRA, AV_PIX_FMT_X2BGR10LE, AV_PIX_FMT_RGBA64LE})
  for (unsigned bits : {8u,10u,12u})
  for (bool limited : {false,true})
  for (bool wide : {false,true})
  for (double gamma : {2.2,2.4,2.35}) {
    constexpr unsigned w=257,h=3;
    const unsigned step=format==AV_PIX_FMT_RGBA64LE?8:4;
    auto storage=std::make_unique<uint8_t[]>(w*h*step);
    for(size_t i=0;i<w*h*step;++i)storage[i]=uint8_t(i*37+(i/257)*13);
    CaptureResult file;
    file.width=w;file.height=h;file.stride=-int(w*step);file.format=format;
    file.colorEncodingVerified=false;file.referenceCarrier.pending=true;
    auto& target=file.referenceCarrier.sdr.emplace(bits,limited,gamma,wide);
    float gamut[3][3]={{1.66f,-.59f,-.07f},{-.12f,1.13f,-.01f},{-.02f,-.10f,1.12f}};
    std::memcpy(target.gamut,gamut,sizeof(gamut));
    const auto fmt=format==AV_PIX_FMT_RGBA?DVBRIDGE::SDRScreenshotFormat::RGBA8:
        format==AV_PIX_FMT_BGRA?DVBRIDGE::SDRScreenshotFormat::BGRA8:
        format==AV_PIX_FMT_X2BGR10LE?DVBRIDGE::SDRScreenshotFormat::RGB10:
        DVBRIDGE::SDRScreenshotFormat::RGBA16;
    std::vector<uint16_t> expected(w*h*4);
    assert(DVBRIDGE::DecodeRGBScreenshot(storage.get(),w,h,fmt,bits,limited,gamma,
                                         expected.data(),wide?gamut:nullptr));
    file.pixels=std::make_shared<CHeapCapturePixels>(std::move(storage));
    auto bad=file;bad.stride*=-1;assert(!DecodeReferenceCarrier(bad));
    bad=file;bad.referenceCarrier.cropWidth=2;assert(!DecodeReferenceCarrier(bad));
    bad=file;bad.referenceCarrier.sdr->gamma=NAN;assert(!DecodeReferenceCarrier(bad));
    assert(!bad.colorEncodingVerified && bad.referenceCarrier.pending);
    assert(DecodeReferenceCarrier(file) && file.colorEncodingVerified && !file.referenceCarrier.pending);
    assert(file.format==AV_PIX_FMT_RGBA64LE && file.stride==-int(w*8));
    CScopedCapturePixels locked(*file.pixels);
    assert(!std::memcmp(locked.data(),expected.data(),expected.size()*sizeof(uint16_t)));
  }
  constexpr unsigned width=960, height=540;
  auto raw=std::make_unique<uint8_t[]>(width*height*4);
  for (size_t i=0;i<width*height*4;++i) raw[i]=uint8_t((i*73+31)%256);
  CaptureResult result;
  result.pixels=std::make_shared<CHeapCapturePixels>(std::move(raw));
  result.width=width;result.height=height;result.stride=-int(width*4);
  result.format=AV_PIX_FMT_RGBA;result.colorEncodingVerified=false;
  result.identity={12,34,56,78,90,1};
  result.referenceCarrier.pending=true;
  result.referenceCarrier.decode={0.7f,0.13f,0.09f,0.04f,0.67f,0.15f,0.11f,0.02f,0.65f,0.16f,0.1f,0.01f};
  result.referenceCarrier.linear={1,0,0,0,1,0,0,0,1};
  auto original=result.pixels;
  const auto identity=result.identity;
  std::vector<uint16_t> expected(width*height*4);
  {
    CScopedCapturePixels source(*original);
    assert(DVBRIDGE::DecodeReferenceScreenshot(source.data(), width,height,
        result.referenceCarrier.decode.data(),result.referenceCarrier.linear.data(),expected.data()));
  }
  CaptureResult invalid=result;invalid.format=AV_PIX_FMT_BGRA;
  assert(!DecodeStudioReferenceCarrier(invalid));
  assert(invalid.referenceCarrier.pending && !invalid.colorEncodingVerified);
  invalid=result;invalid.height=height+1;
  assert(!DecodeStudioReferenceCarrier(invalid));
  assert(DecodeStudioReferenceCarrier(result));
  assert(!result.referenceCarrier.pending && result.colorEncodingVerified);
  assert(result.format==AV_PIX_FMT_RGBA64LE && result.stride==-int(width*8));
  assert(result.identity==identity && result.pixels!=original);
  CScopedCapturePixels converted(*result.pixels);
  assert(!std::memcmp(converted.data(),expected.data(),expected.size()*sizeof(uint16_t)));
  CScopedCapturePixels retained(*original);
  for(size_t i=0;i<width*height*4;++i) assert(retained.data()[i]==uint8_t((i*73+31)%256));
}
'''
        with tempfile.TemporaryDirectory() as d:
            path=Path(d); (path/'test.cpp').write_text(program)
            prefix=Path(os.environ['FFMPEG_TEST_PREFIX'])/'include'
            built=subprocess.run(['c++','-std=c++20','-O2','-I'+str(TREE/'xbmc'),
                '-I'+str(prefix),str(path/'test.cpp'),'-o',str(path/'test')],capture_output=True,text=True)
            self.assertEqual(built.returncode,0,built.stderr)
            ran=subprocess.run([str(path/'test')],capture_output=True,text=True)
            self.assertEqual(ran.returncode,0,ran.stderr)
