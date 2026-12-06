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
  assert(!observer.Read(0,now,first,2).clipping);
  assert(!observer.Read(0,now,seek,1).clipping);
}
