/* SPDX-License-Identifier: GPL-2.0-or-later */
#include "cores/VideoPlayer/CB1AdvancedTone.h"
#include <algorithm>
#include <cassert>
#include <chrono>
#include <cmath>
#include <iostream>
#include <vector>
using namespace CB1::ToneCurves;
int main()
{
  for (const float peak : {100.f,600.f,1000.f,2300.f})
  {
    Curve draft;
    draft.name="Studio QA";
    draft.route=peak==100.f?Route::HdrToSdr:Route::HdrToHdr10;
    draft.targetNits=peak;
    draft.curveEnabled=false;
    draft.advanced=MakeAdvancedPreset(ShadowPreset::Open,HighlightPreset::Soft);
    draft.advanced->referenceWhiteNits=peak==100.f?60.f:203.f;
    const float white=draft.advanced->referenceWhiteNits;
    assert(ValidProfile(draft));
    std::vector<double> micros;
    for (unsigned i=0;i<1000;++i)
    {
      const auto start=std::chrono::steady_clock::now();
      const auto preview=SampleAdvancedQuick(draft,.005f,white,256);
      const auto elapsed=std::chrono::steady_clock::now()-start;
      assert(preview && preview->points.size()==256 && !preview->noHighlightHeadroom);
      if (!i)
      {
        float lastX=-1.f,lastY=-1.f;
        for (const auto &p:preview->points)
        {
          assert(std::isfinite(p[0]) && std::isfinite(p[1]));
          assert(p[0]>=lastX && p[1]>=lastY && p[1]>=0 && p[1]<=peak+.001f);
          lastX=p[0];lastY=p[1];
        }
      }
      micros.push_back(std::chrono::duration<double,std::micro>(elapsed).count());
    }
    std::sort(micros.begin(),micros.end());
    std::cout << "peak="<<peak<<" samples=256 p50_us="<<micros[500]<<" p95_us="<<micros[950]<<'\n';
  }
}
