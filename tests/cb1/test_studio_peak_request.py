"""The observation token is one-shot while the capture's demand stays immutable."""
from pathlib import Path
import subprocess
import tempfile
import unittest
from test_native_video_source import TREE, body


class StudioPeakRequest(unittest.TestCase):
    def test_request_claimed_once_without_changing_spec(self):
        source = (TREE / 'xbmc/rendering/capture/CaptureService.cpp').read_text()
        implementation = body(source, 'bool CCaptureService::TakeStudioPeakRequest(bool retry)')
        peek = body(source, 'CCaptureService::StudioPeakRequest()')
        program = r'''
#include <cassert>
#include <memory>
#include <mutex>
#include <vector>
enum class CaptureState {PENDING,LATCHED,IN_FLIGHT};
struct Request {struct {bool studio,studioPeak;} spec; CaptureState state; bool studioPeakTaken{};};
struct CCaptureService {
    std::mutex m_lock;
    std::vector<std::shared_ptr<Request>> m_stack;
    bool TakeStudioPeakRequest(bool retry = false) BODY
    std::shared_ptr<Request> StudioPeakRequest() PEEK
};
int main(){
    CCaptureService s;
    assert(!s.TakeStudioPeakRequest());
    assert(!s.StudioPeakRequest());
    auto sample=std::make_shared<Request>(Request{{true,true},CaptureState::LATCHED});
    auto normal=std::make_shared<Request>(Request{{false,false},CaptureState::LATCHED});
    sample->state=CaptureState::PENDING;s.m_stack={sample,normal};
    assert(!s.TakeStudioPeakRequest());
    normal->state=CaptureState::PENDING;sample->state=CaptureState::LATCHED;
    assert(s.StudioPeakRequest()==sample);
    assert(s.StudioPeakRequest()==sample);
    assert(s.TakeStudioPeakRequest());
    assert(sample->spec.studioPeak);
    assert(!s.TakeStudioPeakRequest());
    assert(s.TakeStudioPeakRequest(true));
    assert(sample->spec.studioPeak);
    auto noSample=std::make_shared<Request>(Request{{true,false},CaptureState::LATCHED});
    sample->state=CaptureState::IN_FLIGHT;
    assert(!s.TakeStudioPeakRequest(true));
    assert(!s.StudioPeakRequest());
    s.m_stack.push_back(noSample);
    assert(!s.TakeStudioPeakRequest());
}
'''.replace('BODY', implementation).replace('PEEK', peek)
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp)
            (path / 'test.cpp').write_text(program)
            subprocess.run(['c++', '-std=c++20', str(path / 'test.cpp'), '-o', str(path / 'test')], check=True)
            result = subprocess.run([str(path / 'test')], capture_output=True, text=True)
            self.assertEqual(result.returncode, 0, result.stderr)


if __name__ == '__main__':
    unittest.main()
