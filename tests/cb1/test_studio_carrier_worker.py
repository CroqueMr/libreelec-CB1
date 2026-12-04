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
