/* SPDX-License-Identifier: GPL-2.0-or-later */
#include "OmniphonyMeterQueue.h"
#include <array>
#include <cassert>
#include <iostream>

using namespace KODI::AUDIO::OMNIPHONY;

int main()
{
  MeterQueue<int> meter;
  for (int i=0; i<10; i++)
    assert(!meter.Submit(i, 480, 48000, 0.110));
  assert(*meter.Submit(10,480,48000,0.110)==0);
  assert(*meter.Submit(11,480,48000,0.110)==1);
  assert(!meter.Submit(12,480,48000,0.130));
  assert(*meter.Submit(13,480,48000,0.020)==12);
  meter.Clear();
  assert(!meter.Submit(20,480,48000,0.020));
  assert(*meter.Submit(21,480,48000,0.020)==20);
  assert(!meter.Submit(22,480,48000,NAN));
  assert(!meter.Submit(23,480,48000,0.020));
  for (const int frames : {40,128,480,1536,2048})
  {
    meter.Clear();
    int hits=0;
    for (int i=0; i<10000; i++)
    {
      const auto* displayed=meter.Submit(i,frames,48000,.66);
      const int head=(i+1)*frames-31680;
      if (displayed)
      {
        const auto error=head-*displayed*frames;
        assert(error>=0 && error<480+frames);
        hits++;
      }
      else if (head<0)
        assert(!hits);
    }
    assert(hits>500);
  }
  meter.Clear();
  assert(!meter.Submit(1, 480, 48000, .3));
  assert(!meter.Submit(2, 480, 48000, .3));
  assert(!meter.Advance(48000, .021));
  assert(*meter.Advance(48000, .02) == 1);
  assert(*meter.Advance(48000, 0) == 2);
  assert(!meter.Advance(48000, 0) && meter.Empty());

  struct Peak
  {
    struct Object { uint32_t id{}; float peak{}, gain_db{}; bool muted{}; };
    std::array<Object, 2> objects{};
    std::array<float, 2> levels{};
    uint32_t audible{}, count{2};
    float rms{};
  };
  MeterQueue<Peak> scope;
  for (int i=0; i<12; ++i)
  {
    Peak p;
    p.rms = i==5 ? .5f : 0;
    p.objects[0].id = 3;
    p.objects[0].peak = i==5 ? .7f : (i==2 || i==8 || i==9 ? .95f : 0.f);
    p.objects[0].muted = i==2 || i==8;
    p.objects[0].gain_db = i==9 ? -128.f : 0.f;
    p.objects[1].id = i;
    p.objects[1].peak = i==6 ? .8f : 0;
    p.levels[0] = i==5 ? .9f : 0;
    assert(!scope.Submit(p,40,48000,.5,MergePeaks<Peak>));
  }
  auto* frame = scope.Advance(48000,0);
  assert(frame && frame->levels[0] == .9f && frame->objects[0].peak == .7f);
  assert(frame->objects[1].id == 0 && frame->objects[1].peak == 0);
  assert(frame->audible == 1 && std::abs(double(frame->rms)-std::sqrt(.25 / 12)) < 1e-6);
  std::cout << "PASS 50000 blocks, partial frames, EOF, 40-sample peaks and muted transients, reset and resync\n";
}
