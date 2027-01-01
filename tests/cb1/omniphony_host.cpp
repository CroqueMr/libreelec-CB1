/* SPDX-License-Identifier: GPL-2.0-or-later */
#include "OmniphonySession.h"
#include "OmniphonyTimeline.h"

#include <chrono>
#include <cstdio>
#include <cstdlib>
#include <fstream>
#include <iterator>
#include <stdexcept>
#include <string>
#include <vector>
#include <thread>

using namespace KODI::AUDIO::OMNIPHONY;
void Check(bool ok, const char* message)
{
  if (!ok)
    throw std::runtime_error(message);
}

struct Sample
{
  std::string file, codec;
  uint32_t rate, frames;
  std::vector<size_t> sizes;
};

static const Sample corpus[]{
    {"joc_atmos_1s.eac3", "eac3", 48000, 72192, std::vector<size_t>(47, 3072)},
    {"ac3_tone_11f.ac3", "ac3", 48000, 16896, std::vector<size_t>(11, 384)},
    {"dts_core_tone_10f.dts", "dts", 48000, 5120, std::vector<size_t>(10, 428)},
    {"dts_core_96k_mono_tone_10f.dts", "dts", 16000, 5120, std::vector<size_t>(10, 384)},
    {"wide_residual.thd", "truehd", 44100, 80, {196, 134}},
    {"", "", 48000, 4800, {}}};

int main(int argc, char** argv)
try
{
  Check(argc >= 5, "usage: host fixtures config bridges reference [iterations]");
  printf("Omniphony %s\n", Version().c_str());
  Check(!Version().empty(), "runtime missing");
  Timeline timeline;
  timeline.Observe(NAN, 32000, 0);
  timeline.Observe(1032000, 32000, 0);
  timeline.Observe(1314000, 32000, 18000);
  Check(timeline.Limit(2945,1536,48000)==127, "FIR-delayed packet split");
  Check(timeline.At(0,-1)==1000000 && timeline.At(32000,-1)==1032000 &&
        timeline.At(64000,-1)==1314000,"PTS gap or late anchor");
  timeline = {};
  timeline.Observe(0,32000,0);
  timeline.Observe(32001,32000,32000);
  Check(timeline.At(32000,-1)==32000,"rounded PTS");
  timeline = {};
  timeline.Observe(0,40e6/48000,0);
  timeline.Observe(250000+40e6/48000,40e6/48000,0);
  Check(timeline.At(0,-1,.5e6/48000)==0 && timeline.Limit(0,80,48000)==40 &&
        timeline.At(40e6/48000,-1,.5e6/48000)>250000,"TrueHD split");
  timeline = {};
  constexpr double dtsUs = 512e6 / 48000;
  for (int i = 0; i < 9000; ++i)
  {
    const double start = i * dtsUs;
    const double pts = std::round(start / 1000.) * 1000. + (i % 10 == 1 ? 2000. : 0.);
    timeline.ObserveDTSCore(pts, start);
    Check(std::abs(timeline.At(start, -1) - start) < 2500., "DTS core timestamp drift");
  }
  timeline = {};
  timeline.ObserveDTSCore(NAN, 0);
  timeline.ObserveDTSCore(dtsUs, dtsUs);
  timeline.ObserveDTSCore(2 * dtsUs + 250000., 2 * dtsUs);
  Check(timeline.At(0, -1) == 0 && timeline.Limit(512, 1024, 48000) == 512 &&
        std::abs(timeline.At(2 * dtsUs, -1) - 2 * dtsUs - 250000.) < 1., "DTS delayed gap");
  const int count = argc > 5 ? std::max(1, atoi(argv[5])) : 1;
  const bool paced = argc > 6 && std::string(argv[6]) == "paced";
  const std::string cfg(argv[2]);
  for (int n : {6, 8})
  {
    const uint8_t layout51[] = {0,1,2,3,4,5};
    const uint8_t layout71[] = {0,1,2,3,14,15,4,5};
    const auto* labels = n == 6 ? layout51 : layout71;
    for (int channel = 0; channel < n; ++channel)
    {
      auto render = [&](float gain, bool invalid = false) {
        Session s;
        Check(s.Open(nullptr,48000,cfg + "/speakers.yaml", cfg + (n==6 ? "/5.1.yaml" : "/7.1.yaml"),
                     argv[4],false), "filter open");
        std::vector<std::vector<float>> bank(n);
        bank[channel] = {gain};
        if (invalid)
        {
          Check(!s.Prepare(48000,bank),"accepted silent/invalid FIR");
          return 0.;
        }
        Check(s.Label(channel) == labels[channel],"FIR order");
        Check(s.Prepare(48000,bank),"prepare FIR");
        std::vector<float> block(n*2048,0.f);
        block[n*512+channel] = .25f;
        double peak = 0;
        for (auto pass : {0, 1})
        {
          if (pass)
            s.Reset();
          std::vector<float> silence(n*2048,0.f);
          Check(s.PCM(silence.data(),2048,labels,n),"priming");
          Check(s.Latency() > 0 && s.Frames()+s.Latency()==2048,"FIR latency");
          Check(s.PCM(block.data(),2048,labels,n),"PCM");
          double after = 0;
          for(size_t i=0;i<s.Frames();i++)
            after=std::max(after,std::abs(double(s.Data()[n*i+channel])));
          Check(!pass || std::abs(peak-after)<1e-4,"reset changed peak");
          peak=after;
        }
        return peak;
      };
      double full = render(1.f);
      double half = render(.5f);
      printf("correction %dch label=%d peak=%.6f ratio=%.4f\n",n,labels[channel],full,half/full);
      Check(std::abs(full-.25)<.001 && std::abs(half/full-.5)<.001,"FIR ratio");
      if (channel == 0)
      {
        render(0.f,true);
        render(NAN,true);
      }
    }
  }
  for (auto mode : {6, 8, 2})
  {
    for (const Sample& item : corpus)
    {
      if (count > 1 && item.frames != 72192)
        continue;
      std::string cfg(argv[2]);
      std::ifstream input(std::string(argv[1]) + "/" + item.file, std::ios::binary);
      std::vector<uint8_t> file;
      if (!item.file.empty())
        file.assign(std::istreambuf_iterator<char>(input), std::istreambuf_iterator<char>());
      Session s;
      Check(s.Open(item.codec.empty() ? nullptr : item.codec.c_str(), item.rate, cfg + (mode == 2 ? "/headphones.yaml" : "/speakers.yaml"),
                   cfg + (mode == 6 ? "/5.1.yaml" : "/7.1.yaml"), item.codec.empty() ? argv[4] : argv[3], mode == 2), "open");
      Check(s.Channels() == static_cast<unsigned>(mode), "count");
      OrenderObject scene[128]{};
      s.Objects(scene, 128);
      size_t maxObjects = 0, active = 0;
      double energy = 0.0;
      std::vector<float> times;
      const auto begin = std::chrono::steady_clock::now();
      for (int n = 0; n < count; ++n)
      {
        if (n)
          s.Reset();
        uint64_t frames = 0;
        auto consume = [&] {
          Check(s.Position() == frames, "clock discontinuity");
          frames += s.Frames();
          for (size_t i = 0; i < s.Frames() * mode; i++)
            energy += s.Data()[i] * s.Data()[i];
          size_t objects = s.Objects(scene, 128);
          maxObjects = std::max(maxObjects, objects);
          size_t playing = 0;
          for (size_t j = 0; j < objects; ++j)
          {
            auto& o = scene[j];
            Check(std::isfinite(o.x+o.y+o.z+o.peak+o.gain_db), "invalid pose");
            playing += o.peak > 0.00001f && o.gain_db > -128 && !o.muted;
          }
          active = std::max(active, playing);
        };
        size_t pos = 0;
        for (auto size : item.sizes)
        {
          Check(pos + size <= file.size(), "invalid fixture");
          auto start = std::chrono::steady_clock::now();
          Check(s.Packet(file.data()+pos, size, 1000000+pos), "packet");
          pos += size;
          consume();
          times.push_back(std::chrono::duration<float,std::milli>(std::chrono::steady_clock::now()-start).count());
          if (paced)
            std::this_thread::sleep_until(begin + std::chrono::microseconds(
                (uint64_t(n)*item.frames+frames)*1000000/item.rate));
        }
        if (item.file.empty())
        {
          const uint8_t layout[]{0,1,2,3,14,15,4,5};
          std::vector<float> pcm(8*item.frames);
          for (size_t ch=0;ch<8;++ch)
            pcm[8*(ch*512+1)+ch]=0.5f;
          Check(s.PCM(pcm.data(), item.frames, layout, 8), "host PCM");
          consume();
        }
        do
        {
          Check(s.Finish(), "decoder drain");
          consume();
        } while (s.Frames());
        Check(s.Finish() && !s.Frames(), "double drain");
        if (paced)
          std::this_thread::sleep_until(begin + std::chrono::microseconds(
              (uint64_t(n)*item.frames+frames)*1000000/item.rate));
        Check(frames == item.frames, "duration");
        Check(std::isfinite(energy) && energy > 0.0, "silence or non-finite");
      }
      const double seconds = std::chrono::duration<double>(std::chrono::steady_clock::now()-begin).count();
      std::sort(times.begin(),times.end());
      printf("%s %dch samples=%u latency=%u objects=%zu active=%zu rms=%.6f xRT=%.2f p99_ms=%.2f\n",
             item.file.empty() ? "PCM" : item.file.c_str(),mode,item.frames,s.Latency(),maxObjects,active,
             sqrt(energy/(count*double(item.frames)*mode)), count*double(item.frames)/item.rate/seconds,
             times.empty() ? 0 : times[static_cast<size_t>(times.size()*.99)]);
      fflush(stdout);
      Check(item.frames == 72192 ? (maxObjects && active) : !maxObjects, "wrong objects");
    }
  }
  return 0;
}
catch (const std::exception& e)
{
  fprintf(stderr,"FAIL: %s\n",e.what());
  return 1;
}
