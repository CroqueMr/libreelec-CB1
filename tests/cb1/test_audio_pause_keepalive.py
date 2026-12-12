"""Exercise pause keep-alive transitions using the production control handlers."""

import unittest
from test_native_video_source import TREE, body
import test_audio_information_wiring as wiring


class AudioPauseKeepAlive(unittest.TestCase):
    run_cpp = wiring.AudioInformationWiring.run_cpp

    def test_pause_survives_settings_changes_and_sink_reconfiguration(self):
        root = TREE / 'xbmc/cores/AudioEngine/Engines/ActiveAE'
        engine = (root / 'ActiveAE.cpp').read_text()
        sink = (root / 'ActiveAESink.cpp').read_text()
        config = engine.split('// resample buffers for streams', 1)[1]
        config = config.split('    AEAudioFormat outputFormat;', 1)[0].split('{', 1)[1]
        idle = engine.split('case AE_TOP_CONFIGURED_IDLE:', 1)[1]
        resume = idle.split('case CActiveAEControlProtocol::RESUMESTREAM:', 1)[1]
        resume = resume.split('case CActiveAEControlProtocol::FLUSHSTREAM:', 1)[0]
        control = sink.split('case S_TOP_CONFIGURED:', 1)[1]
        control = control.split('case CSinkControlProtocol::VOLUME:', 1)[0]
        control = control.split('switch (signal)', 1)[1].split('{', 1)[1]
        setting = sink.split('case CSinkControlProtocol::SETSILENCETIMEOUT:', 1)[1]
        setting = setting.split('case CSinkControlProtocol::SETNOISETYPE:', 1)[0]
        silence = sink.split('case S_TOP_CONFIGURED_SILENCE:', 1)[1]
        silence = silence.split('case CSinkControlProtocol::TIMEOUT:', 1)[1]
        silence = silence.split('        default:', 1)[0]
        code = r'''
#include <cassert>
#include <chrono>
#include <memory>
#include <vector>
using namespace std::chrono_literals;
namespace XbmcThreads {
  template <class T> struct EndTime { static T Max() { return T::max(); } };
}
struct Message { int signal; void* data; };
struct CSinkControlProtocol { enum { STREAMING, STREAMPAUSED }; };
struct CAEStreamInfo { enum { STREAM_TYPE_DTSHD_MA, STREAM_TYPE_DTSHD }; int m_type=-1; };
enum { AE_FMT_RAW=1, AE_FMT_PCM };
enum { S_TOP_UNCONFIGURED, S_TOP_CONFIGURED_IDLE, S_TOP_CONFIGURED_PLAY,
       S_TOP_CONFIGURED_SILENCE, S_TOP_CONFIGURED_SUSPEND, AE_TOP_CONFIGURED_PLAY };
struct Timer {
  std::chrono::milliseconds duration{};
  bool IsTimePast() const { return duration == 0ms; }
  void Set(std::chrono::milliseconds value) { duration = value; }
};
struct CActiveAESink {
  int m_state=S_TOP_CONFIGURED_IDLE;
  bool m_extStreaming=false, m_extStreamPaused=false, m_extAppFocused=true, m_needIecPack=true;
  bool m_extError=false;
  std::chrono::milliseconds m_extTimeout{}, m_extSilenceTimeout{};
  std::chrono::minutes m_silenceTimeOut=1min;
  Timer m_extSilenceTimer;
  struct { int m_dataFormat=AE_FMT_RAW; } m_requestedFormat;
  struct { CAEStreamInfo m_streamInfo; } m_sinkFormat;
  struct Device { void Deinitialize() {} };
  std::unique_ptr<Device> m_sink=std::make_unique<Device>();
  int m_sampleOfSilence=0, silenceWrites=0;
  void OutputSamples(int*) { ++silenceWrites; }
  void SetSilenceTimer() @TIMER@
  void SetTimeout(Message* msg) { @SETTING@ }
  void OnControl(Message* msg) { switch (msg->signal) { @CONTROL@ } }
  void OnSilenceTimeout() { @SILENCE@ }
};
struct CAESyncInfo { enum class AESyncState { SYNC_START }; };
struct CActiveAEStream {
  bool m_paused=true, m_started=false;
  CAESyncInfo::AESyncState m_syncState{};
};
struct Engine {
  struct Port {
    CActiveAESink& sink;
    int last=-1;
    void SendOutMessage(int signal, const void* data=nullptr, unsigned long=0) {
      last=signal;
      bool value=data && *static_cast<const bool*>(data);
      Message message{signal,&value};
      sink.OnControl(&message);
    }
  };
  struct Sink { Port m_controlPort; } m_sink;
  std::vector<CActiveAEStream*> m_streams;
  int m_state=0;
  std::chrono::milliseconds m_extTimeout{};
  void Configure() { @CONFIG@ }
  void ResumeFromIdle(Message* msg) { @RESUME@ }
};
int main() {
  CActiveAESink sink;
  CActiveAEStream stream;
  Engine engine{{{sink}}, {&stream}};
  engine.Configure();
  assert(engine.m_sink.m_controlPort.last == CSinkControlProtocol::STREAMING);
  stream.m_started=true;
  engine.Configure();
  assert(sink.m_extStreamPaused && sink.m_extSilenceTimer.duration==std::chrono::milliseconds::max());

  int minutes=0;
  Message setting{0,&minutes};
  sink.SetTimeout(&setting);
  assert(sink.m_extStreamPaused && sink.m_extSilenceTimer.IsTimePast());
  sink.OnSilenceTimeout();
  assert(sink.silenceWrites==0 && sink.m_state==S_TOP_CONFIGURED_PLAY);
  engine.Configure();
  assert(sink.m_extStreamPaused && sink.m_extSilenceTimer.IsTimePast());

  sink.m_state=S_TOP_CONFIGURED_IDLE;
  minutes=1;
  sink.SetTimeout(&setting);
  assert(sink.m_state==S_TOP_CONFIGURED_SILENCE && !sink.m_extSilenceTimer.IsTimePast());
  auto* paused=&stream;
  Message resume{0,&paused};
  engine.ResumeFromIdle(&resume);
  assert(!stream.m_paused && !sink.m_extStreamPaused && sink.m_extStreaming);

  bool stopped=false;
  Message stop{CSinkControlProtocol::STREAMING,&stopped};
  sink.OnControl(&stop);
  assert(!sink.m_extStreamPaused && sink.m_extSilenceTimer.duration==1min);
}
'''
        for token, fragment in {'TIMER':body(sink, 'void CActiveAESink::SetSilenceTimer('),
                                'SETTING':setting, 'CONTROL':control, 'SILENCE':silence,
                                'CONFIG':config, 'RESUME':resume}.items():
            code = code.replace(f'@{token}@', fragment)
        self.run_cpp(code)