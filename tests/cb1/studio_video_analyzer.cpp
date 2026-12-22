/* SPDX-License-Identifier: GPL-2.0-or-later */
#include "rendering/capture/StudioVideoAnalyzer.h"

#include <cassert>
#include <chrono>
#include <limits>

using namespace KODI::RENDERING::CAPTURE;

int main()
{
  using namespace std::chrono;
  StudioVideoAnalyzer observer;
  const auto now = steady_clock::now();
  const AnalyzerKey first{7, 42, 3, 5, 6};
  assert(!observer.Active());
  assert(observer.Read(0, now, first).history.empty());
  assert(observer.Active(now));
  assert(!observer.Active(now + seconds(2)));
  AnalyzerImage image;
  image.width = 3;
  image.height = 2;
  image.luminance = {0, 0.1f, 20, 25, 99, 100};
  const auto scope = AnalyzeStudioImage(image);
  assert(scope.peak == 100);
  assert(scope.mean > 40 && scope.mean < 41);
  assert(scope.histogram[0] == 1);
  assert(scope.histogram[EncodeStudioPq(20)] == 1);
  assert(scope.histogram[EncodeStudioPq(25)] == 1);
  assert(scope.waveform[EncodeStudioPq(100) * AnalyzerScope::Levels / 1024 *
                        AnalyzerScope::Columns + 2 * AnalyzerScope::Columns / 3] == 1);
  const auto ranges = AnalyzeStudioImage({7, 1, {0, 99.99f, 100, 400, 400.01f, 10000, -1}});
  assert((ranges.bands == std::array<unsigned, 3>{2, 2, 2}));
  assert(ranges.histogram.back() == 1);
  // A single declared source peak sets both columns, even on SDR conversion.
  for (const auto& [peak, lo, hi] : std::array<std::array<unsigned, 3>, 6>{{
           {100, 10, 40}, {600, 60, 240}, {1000, 100, 400}, {2000, 200, 800},
           {4000, 400, 1600}, {10000, 1000, 4000}}})
  {
    const auto input = AnalyzeStudioImage(
        {7, 1, {0, lo - .01f, float(lo), float(hi), hi + .01f, float(peak), -1}}, peak);
    const auto output = AnalyzeStudioImage({3, 1, {0, 8, 100}}, peak);
    assert(input.lowerNits == lo && input.upperNits == hi);
    assert(output.lowerNits == lo && output.upperNits == hi);
    assert((input.bands == std::array<unsigned, 3>{2, 2, 2}));
    if (peak == 4000)
      assert((output.bands == std::array<unsigned, 3>{3, 0, 0}));
  }
  for (const float missing : {0.f, -1.f, 10001.f, std::numeric_limits<float>::infinity(),
                              std::numeric_limits<float>::quiet_NaN()})
  {
    const auto unknown = AnalyzeStudioImage(image, missing);
    assert(unknown.lowerNits == 100 && unknown.upperNits == 400);
    assert(unknown.bands == scope.bands);
  }
  const auto rounded = AnalyzeStudioImage({3, 1, {99.9f, 100, 400}}, 999.f);
  assert(rounded.lowerNits == 100 && rounded.upperNits == 400);
  assert((rounded.bands == std::array<unsigned, 3>{1, 2, 0}));
  assert(ranges.peak == 10000);
  assert(AnalyzeStudioImage({65536, 65536, {}}).peak == -1);
  assert(AnalyzeStudioImage({0x80000001, 2, {0, 1}}).peak == -1);
  // Mask edge mattes in raster space, including asymmetric frames. A true black
  // patch inside the film and a profile lifting the output black must both survive.
  for (const auto& edges : {std::array{0, 6, 0, 6}, {18, 0, 18, 0}, {8, 3, 16, 5},
                            {0, 1, 0, 0}, {1, 0, 0, 0}, {0, 0, 1, 0}, {0, 0, 0, 1},
                            {0, 0, 0, 0}, {28, 4, 28, 4}, {0, 8, 0, 7}, {35, 3, 43, 4}})
  {
    auto [l, t, r, b] = edges;
    AnalyzerImage src{96,54,{}}, dst{96,54,{}};
    for (int y = 0; y < 54; ++y)
      for (int x = 0; x < 96; ++x)
      {
        const bool matte = x < l || x >= 96-r || y < t || y >= 54-b;
        src.luminance.push_back(matte ? ((x+y)%3)*.0004f : x==40 && y==40 ? 0.f : 50.f);
        dst.luminance.push_back(matte ? 5.f : 40.f);
        src.pqRgb.push_back(PackStudioRgb(0,0,0));
      }
    ExcludeAnalyzerBars(src, &dst);
    const auto cropped = AnalyzeStudioImage(src);
    const unsigned visible = (96-l-r)*(54-t-b);
    assert(cropped.bands[0] == visible && cropped.histogram.front() == 1);
    assert(std::count(cropped.pqRgb.begin(), cropped.pqRgb.end(), 1u) == visible);
    assert(AnalyzeStudioImage(dst).mean == 40);
    assert(CompareStudioImages(src, dst, 40)->valid == visible);
  }
  AnalyzerImage fade{96,54,std::vector<float>(96*54,0.f)};
  fade.luminance[1000] = .003f;
  ExcludeAnalyzerBars(fade);
  assert(AnalyzeStudioImage(fade).bands[0] == 96*54);
  for (size_t i = 0; i < fade.luminance.size(); ++i)
    fade.luminance[i] = (i / 96) * .001f;
  ExcludeAnalyzerBars(fade);
  assert(AnalyzeStudioImage(fade).bands[0] == 96*54);

  // Reject isolated encoding noise in a matte without dropping black patches
  // inside the film. Clipping must use precisely the same valid raster.
  AnalyzerImage window{96,54,std::vector<float>(96*54,0.f)};
  for (int y=7; y<47; ++y)
    for (int x=9; x<78; ++x)
      window.luminance[y*96+x] = x==35 ? 0.f : 50.f;
  window.luminance[4*96+56]=750.f;
  auto lifted=window;
  for (auto& sample : lifted.luminance)
    if (sample==0.f) sample=2.f;
  ExcludeAnalyzerBars(window,&lifted);
  assert(AnalyzeStudioImage(window).peak==50.f);
  assert(AnalyzeStudioImage(window).histogram[0]==40);
  assert(CompareStudioImages(window,lifted,100)->valid==69*40);
  assert(AnalyzeStudioImage(lifted).histogram[EncodeStudioPq(2)]==40);

  AnalyzerImage colors{3, 1, {20, 0, 100}};
  colors.pqRgb = {PackStudioRgb(333, 0, 0), 0, PackStudioRgb(0, 0, 731)};
  const auto channels = AnalyzeStudioImage(colors);
  assert(channels.rgbWidth == 3 && channels.pqRgb == colors.pqRgb);
  assert(scope.pqRgb.empty());
  colors.luminance[0] = -1;
  assert(AnalyzeStudioImage(colors).pqRgb[0] == 0);
  colors.pqRgb = {0, 0, 0};
  assert(AnalyzeStudioImage(colors).pqRgb.empty());

  observer.Publish(first, {1, 0.0, 0.0, 100}, AnalyzerScopes{scope, scope}, now);
  observer.Publish(first, {1, 0.0, 0.0, 100}, AnalyzerScopes{scope, scope}, now);
  observer.Publish(first, {2, 0.0417, -1.0, -1}, {}, now);
  const auto page = observer.Read(0, now, first);
  assert(page.history.size() == 2);
  assert(page.history[1].measuredPeak == -1);
  assert(!page.scope);
  const auto frozen = observer.Read(page.sequence,now,first,1,true);
  assert(frozen.history.empty() && frozen.scope && frozen.scope->input->peak == 100);
  const AnalyzerKey seek{8, 43, 3, 5, 6};
  assert(observer.Read(0, now, seek).history.empty());
  observer.Publish(seek, {1, 9.0, -1, 100}, AnalyzerScopes{scope, scope}, now);
  observer.Publish(first, {3, 0.0834, -1, -1}, {}, now);
  assert(observer.Read(page.sequence, now, seek).history.size() == 1);
  // Reading from the local panel must not consume Studio's frozen frame.
  const auto local = observer.Read(0, now, seek, 0, false, true);
  assert(local.scope && local.scope->output && local.history.size() == 1);
  assert(observer.Read(local.sequence, now, seek, 1, true).scope == local.scope);
  observer.Publish(seek, {2, 9.1, 120, -1, 200}, AnalyzerScopes{scope, {}}, now);
  const auto inputOnly = observer.Read(local.sequence, now, seek);
  assert(inputOnly.scope && !inputOnly.scope->output && inputOnly.history.back().outputPeak < 0);
  assert(!observer.Read(0, now + seconds(2), seek, 2, true).scope);
  assert(observer.Read(0, now + seconds(2), seek).history.empty());
  assert(!observer.Read(0, now, first, 2, true).scope);
  observer.Reset();
  assert(!observer.Active(now));
  assert(observer.Read(0, now, seek).history.empty());
  AnalyzerImage invalid;
  invalid.width = 1;
  invalid.height = 2;
  invalid.luminance = {-1.0f, std::numeric_limits<float>::quiet_NaN()};
  assert(AnalyzeStudioImage(invalid).peak == -1.0f);
  const AnalyzerImage mappedSource{6,1,{0,0.12f,0.25f,40,120,190}};
  const AnalyzerImage mappedOutput{6,1,{0,0,0,40,100,100}};
  const auto mask = CompareStudioImages(mappedSource,mappedOutput,100);
  assert(mask && mask->valid==6 && mask->highlights==2 && mask->shadows==3);
  assert(mask->cells=="222011");
  assert(!CompareStudioImages(mappedSource,mappedOutput,0));
  const AnalyzerImage legitimatelyBright{2,1,{100,100}};
  const auto noClip = CompareStudioImages(legitimatelyBright,legitimatelyBright,100);
  assert(noClip && noClip->cells=="00");
  observer.Reset();
  observer.Read(0,now,first);
  observer.Publish(first,{1,0,1,1},AnalyzerScopes{scope,scope},now,mask);
  assert(observer.Read(0,now,first,1).clipping->cells=="222011");
  const auto current = observer.Read(0,now,first,2);
  assert(!current.clipping && current.valid == 6 && current.highlights == 2 && current.shadows == 3);
  assert(!observer.Read(0,now,first,2,true).valid);
  observer.Publish(first,{2,0.04,1,1},AnalyzerScopes{scope,scope},now);
  assert(!observer.Read(0,now,first,1).valid);
  assert(observer.Read(0,now,first,1,true).valid == 6);
  observer.Publish(first,{3,0.0,1,1},AnalyzerScopes{scope,scope},now);
  assert(observer.Read(0,now,first).history.size() == 1);
  assert(!observer.Read(0,now,first,1,true).scope);
  assert(!observer.Read(0,now,seek,1).clipping);
}
