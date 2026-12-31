"""Run the native InfoLabel cases against distinct source and sink states."""
import os
from pathlib import Path
import subprocess
import tempfile
import unittest
from localization_helpers import catalog
from test_native_video_source import TREE, body


class AudioInformationLabels(unittest.TestCase):
    def test_native_labels_distinguish_source_pcm_raw_core_and_transcode(self):
        text = (TREE/'xbmc/guilib/guiinfo/PlayerGUIInfo.cpp').read_text()
        try:
            start = text.index('    case PLAYER_PROCESS_AUDIOSOURCETITLE:')
        except ValueError:
            self.fail('Native source/output audio InfoLabels are not implemented')
        branch = text[start:text.index('    case PLAYER_PROCESS_AUDIODECODER:', start)]
        names = ['AUDIOSOURCETITLE','AUDIOSOURCEFORMAT','AUDIOSOURCECHANNELS','AUDIOBEDOBJECTSLABEL',
                 'AUDIOBEDOBJECTS','AUDIOPRESENTATION','AUDIODIALNORM','AUDIOSOURCELANGUAGE',
                 'AUDIOSOURCEBITRATE','AUDIOOUTPUTTRANSPORT','AUDIOOUTPUTCODEC','AUDIOOUTPUTDATA','AUDIOOUTPUTCHANNELS',
                 'AUDIODIALNORMINFO']
        ids = '\n'.join('constexpr int PLAYER_PROCESS_'+name+'='+str(n)+';' for n,name in enumerate(names))
        util = (TREE/'xbmc/cores/AudioEngine/Utils/AEUtil.cpp').read_text()
        english = catalog(TREE)
        labels = ''.join(f'case {i}: return "{english[i]}";' for i in (41741, 41792, 41793, 41794, 41795))
        code = r'''
#include "cores/AudioEngine/Utils/AEAudioSourceInfo.h"
#include "cores/AudioEngine/Utils/AEAudioFormat.h"
extern "C" {
#include <libavcodec/avcodec.h>
#include <libavutil/channel_layout.h>
}
#include <cassert>
#include <memory>
#include <string>
#include <fmt/format.h>
IDS
constexpr int CURRENT_STREAM=-1,FLAG_COMMENT=8,FLAG_VISUAL_IMPAIRED=256;
struct Language {std::string value="English";std::string GetEnglishName()const{return value;}};
struct AudioStreamInfo{bool valid=true;AE::AudioSourceInfo source;Language language;int bitrate=0,flags=0;};
namespace AE{enum class SinkMode{Unknown,PCM,Passthrough,Transcoded};struct SinkInfo{AEAudioFormat format;SinkMode mode=SinkMode::Unknown;};}
struct CAEUtil {
 static unsigned DataFormatToBits(AEDataFormat dataFormat) BITS
 static unsigned DataFormatToUsedBits(AEDataFormat dataFormat) USED
 static uint64_t GetAVChannelLayout(const CAEChannelInfo& info) @@LAYOUT@@
};
struct StringUtils {template<typename... T>static std::string Format(fmt::format_string<T...> pattern,T&&... args){return fmt::format(pattern,std::forward<T>(args)...);}};
AudioStreamInfo selected;
struct App {bool hasAudio=true,playing=true;bool HasAudio()const{return hasAudio;}bool IsPlaying()const{return playing;}
 void GetAudioStreamInfo(int index,AudioStreamInfo& info){assert(index==CURRENT_STREAM);info=selected;}};
struct Engine {AE::SinkInfo current;bool GetCurrentSinkInfo(AE::SinkInfo& value){value=current;return current.mode!=AE::SinkMode::Unknown && current.format.m_dataFormat!=AE_FMT_INVALID;}} engine;
struct Cache{AE::AudioSourceInfo source;int bitrate=0;auto GetAudioSourceInfo(){return source;}int GetAudioLiveBitRate(){return bitrate;}}cache;
struct Resources {
 Resources& GetLocalizeStrings(){return *this;}
 std::string Get(int id){switch(id){LABELS default:assert(false);return {};}}
};
struct CServiceBroker{static Resources GetResourcesComponent(){return {};}
 static Engine* GetActiveAE(){return &engine;}static Cache& GetDataCacheCore(){return cache;}};
struct Info {int id;int GetInfo()const{return id;}};
struct Provider{std::shared_ptr<App> m_appPlayer=std::make_shared<App>();
 bool get(Info info,std::string& value){switch(info.GetInfo()){BRANCH default:return false;}return false;}
 std::string label(int id){std::string value;if(!get({id},value))return {};return value;}};
int main(){
 Provider p;engine.current.format.m_dataFormat=AE_FMT_S24NE4;auto& s=selected.source;s.valid=true;s.codec=AV_CODEC_ID_TRUEHD;s.profile=AV_PROFILE_TRUEHD_ATMOS;
 s.uniqueId=4;s.demuxerId=9;s.channels=8;s.channelMask=AV_CH_LAYOUT_7POINT1;s.bitsPerSample=24;s.sampleRate=48000;
 s.bedChannels=6;s.objects=11;s.presentation=16;s.dialnorm=-27;
 cache.source=s;cache.bitrate=4200000;
 assert(p.label(PLAYER_PROCESS_AUDIOSOURCETITLE)=="TrueHD Atmos");
 assert(p.label(PLAYER_PROCESS_AUDIOSOURCEFORMAT)=="24-bit / 48 kHz");
 assert(p.label(PLAYER_PROCESS_AUDIOSOURCECHANNELS)=="7.1");
 assert(p.label(PLAYER_PROCESS_AUDIOBEDOBJECTS)=="6 / 11");
 assert(p.label(PLAYER_PROCESS_AUDIOPRESENTATION)=="16 elements");
 constexpr int dial=PLAYER_PROCESS_AUDIODIALNORMINFO;
 using Field=AE::DialnormReport::Field;
 assert(p.label(dial)=="-27 LKFS");
 s.passthroughDialnorm={Field::DOLBY,27,0,true};
 assert(p.label(PLAYER_PROCESS_AUDIODIALNORM)=="-27 LKFS");
 assert(p.label(dial)=="-27 → [COLOR FF65E18D]-31 LKFS[/COLOR]");
 s.passthroughDialnorm.second=24;
 assert(p.label(dial)=="-27 / -24 → [COLOR FF65E18D]-31 LKFS[/COLOR]");
 s.passthroughDialnorm={Field::DOLBY,27,0,false};
 assert(p.label(dial)=="-27 LKFS · Not applied");
 s.passthroughDialnorm={Field::DOLBY,31,0,false};
 assert(p.label(dial)=="-31 LKFS");
 s.passthroughDialnorm={};
 assert(p.label(PLAYER_PROCESS_AUDIOSOURCELANGUAGE)=="English");
 assert(p.label(PLAYER_PROCESS_AUDIOSOURCEBITRATE)=="4.2 Mb/s");
 engine.current.mode=AE::SinkMode::Passthrough;engine.current.format.m_sampleRate=192000;
 engine.current.format.m_channelLayout=AE_CH_LAYOUT_7_1;engine.current.format.m_streamInfo.m_type=CAEStreamInfo::STREAM_TYPE_TRUEHD;
 assert(p.label(PLAYER_PROCESS_AUDIOOUTPUTTRANSPORT)=="Passthrough");
 assert(p.label(PLAYER_PROCESS_AUDIOOUTPUTDATA)=="RAW");
 assert(p.label(PLAYER_PROCESS_AUDIOOUTPUTCHANNELS).empty());
 assert(p.label(PLAYER_PROCESS_AUDIOOUTPUTCODEC)=="TrueHD Atmos");
 s.profile=AV_PROFILE_UNKNOWN;
 assert(p.label(PLAYER_PROCESS_AUDIOOUTPUTCODEC)=="TrueHD");
 s.codec=AV_CODEC_ID_EAC3;s.profile=AV_PROFILE_EAC3_DDP_ATMOS;
 // While the output switches, never borrow Atmos from a different carrier.
 assert(p.label(PLAYER_PROCESS_AUDIOOUTPUTCODEC)=="TrueHD");
 engine.current.format.m_streamInfo.m_type=CAEStreamInfo::STREAM_TYPE_EAC3;
 assert(p.label(PLAYER_PROCESS_AUDIOOUTPUTCODEC)=="Dolby Digital Plus Atmos");
 s.profile=AV_PROFILE_UNKNOWN;
 assert(p.label(PLAYER_PROCESS_AUDIOOUTPUTCODEC)=="Dolby Digital Plus");
 s.codec=AV_CODEC_ID_TRUEHD;s.profile=AV_PROFILE_TRUEHD_ATMOS;
 engine.current.mode=AE::SinkMode::PCM;engine.current.format.m_sampleRate=48000;
 engine.current.format.m_channelLayout=AE_CH_LAYOUT_2_0;
 assert(p.label(PLAYER_PROCESS_AUDIOOUTPUTTRANSPORT)=="PCM decoded");
 assert(p.label(PLAYER_PROCESS_AUDIOOUTPUTCODEC).empty());
 assert(p.label(PLAYER_PROCESS_AUDIOOUTPUTDATA)=="24-bit / 48 kHz");
 assert(p.label(PLAYER_PROCESS_AUDIOOUTPUTCHANNELS)=="stereo");
 assert(p.label(PLAYER_PROCESS_AUDIOSOURCETITLE)=="TrueHD Atmos");
 s.codec=AV_CODEC_ID_PCM_S24LE;assert(p.label(PLAYER_PROCESS_AUDIOOUTPUTTRANSPORT)=="Native PCM");
 s.codec=AV_CODEC_ID_AAC;engine.current.mode=AE::SinkMode::Transcoded;
 engine.current.format.m_streamInfo.m_type=CAEStreamInfo::STREAM_TYPE_AC3;
 assert(p.label(PLAYER_PROCESS_AUDIOOUTPUTTRANSPORT)=="Transcoded");
 assert(p.label(PLAYER_PROCESS_AUDIOOUTPUTCODEC)=="Dolby Digital");
 assert(p.label(PLAYER_PROCESS_AUDIOOUTPUTDATA)=="RAW");
 s.codec=AV_CODEC_ID_DTS;s.profile=AV_PROFILE_DTS_HD_MA;
 engine.current.mode=AE::SinkMode::Passthrough;engine.current.format.m_streamInfo.m_type=CAEStreamInfo::STREAM_TYPE_DTSHD_MA;
 assert(p.label(PLAYER_PROCESS_AUDIOOUTPUTCODEC)=="DTS-HD MA");
 s.profile=AV_PROFILE_DTS_HD_MA_X;
 assert(p.label(PLAYER_PROCESS_AUDIOOUTPUTCODEC)=="DTS-HD MA DTS:X");
 s.profile=AV_PROFILE_DTS_HD_MA_X_IMAX;
 assert(p.label(PLAYER_PROCESS_AUDIOOUTPUTCODEC)=="DTS-HD MA DTS:X");
 engine.current.format.m_streamInfo.m_type=CAEStreamInfo::STREAM_TYPE_DTSHD_CORE;
 assert(p.label(PLAYER_PROCESS_AUDIOSOURCETITLE)=="DTS-HD MA DTS:X");
 assert(p.label(PLAYER_PROCESS_AUDIOOUTPUTCODEC)=="DTS core");
 engine.current.mode=AE::SinkMode::Transcoded;engine.current.format.m_streamInfo.m_type=CAEStreamInfo::STREAM_TYPE_AC3;
 assert(p.label(PLAYER_PROCESS_AUDIOOUTPUTCODEC)=="Dolby Digital");
 engine.current.mode=AE::SinkMode::Unknown;assert(p.label(PLAYER_PROCESS_AUDIOOUTPUTTRANSPORT).empty());
 s.objects=-1;s.bedChannels=-1;s.presentation=-1;s.dialnorm.reset();
 assert(p.label(PLAYER_PROCESS_AUDIOBEDOBJECTS).empty() && p.label(PLAYER_PROCESS_AUDIODIALNORM).empty());
 assert(p.label(dial).empty());
 s.passthroughDialnorm={Field::DTS_CORE,21,0,true};
 assert(p.label(dial)=="Core -21 → [COLOR FF65E18D]0 dB[/COLOR]");
 s.passthroughDialnorm={Field::DTS_HD,15,0,true};
 assert(p.label(dial)=="HD -15 → [COLOR FF65E18D]0 dB[/COLOR]");
 cache.source.uniqueId=7;selected.bitrate=800000;
 assert(p.label(PLAYER_PROCESS_AUDIOSOURCEBITRATE)=="800 Kb/s (stream)");
 selected.flags=FLAG_COMMENT;assert(p.label(PLAYER_PROCESS_AUDIOSOURCELANGUAGE)=="English (commentary)");
 p.m_appPlayer->hasAudio=false;
 for(int id=0;id<14;++id)assert(p.label(id).empty());
}
'''.replace('LABELS',labels).replace('IDS',ids).replace('BRANCH',branch).replace('BITS',body(util,'unsigned int CAEUtil::DataFormatToBits(')).replace('USED',body(util,'unsigned int CAEUtil::DataFormatToUsedBits(')).replace('@@LAYOUT@@',body(util,'uint64_t CAEUtil::GetAVChannelLayout('))
        prefix=Path(os.environ.get('FFMPEG_AUDIO_TEST_PREFIX',os.environ['FFMPEG_TEST_PREFIX']))
        with tempfile.TemporaryDirectory() as temporary:
            root=Path(temporary);(root/'check.cpp').write_text(code)
            build=subprocess.run(['c++','-std=c++20','-fsanitize=address,undefined','-I'+str(TREE/'xbmc'),
                '-I'+str(prefix/'include'),str(root/'check.cpp'),
                str(TREE/'xbmc/cores/AudioEngine/Utils/AEAudioSourceInfo.cpp'),
                str(TREE/'xbmc/cores/AudioEngine/Utils/AEChannelInfo.cpp'),
                '-L'+str(prefix/'lib'),'-lavcodec','-lavutil','-lfmt','-o',str(root/'check')],capture_output=True,text=True)
            self.assertEqual(build.returncode,0,build.stderr[-6000:])
            run=subprocess.run([str(root/'check')],env=dict(os.environ,LD_LIBRARY_PATH=str(prefix/'lib')),capture_output=True,text=True)
            self.assertEqual(run.returncode,0,run.stderr[-5000:])
