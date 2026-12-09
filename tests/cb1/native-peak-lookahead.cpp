/* SPDX-License-Identifier: GPL-2.0-or-later */
#include "NativePeakLookahead.h"

#include <cassert>
#include <deque>

int main()
{
  using namespace CB1::ToneCurves;
  assert(ParsePeakLookahead(nullptr) == 2);
  assert(ParsePeakLookahead("0") == 0);
  assert(UsePeakLookahead(true, true, 2));
  assert(!UsePeakLookahead(false, true, 6));
  assert(!UsePeakLookahead(true, false, 2));
  assert(!UsePeakLookahead(true, true, 0));
  assert(UseCausalPeakSample(false, true, 98, 99));
  assert(UseCausalPeakSample(true, false, 98, 0));
  assert(UseCausalPeakSample(true, false, 100, 99));
  assert(!UseCausalPeakSample(true, false, 98, 99));
  assert(!UseCausalPeakSample(true, false, 99, 99));
  assert(!UseCausalPeakSample(true, true, 100, 99));
  assert(ParsePeakLookahead("3") == 0);
  assert(ParsePeakLookahead("2") == 2);
  assert(ParsePeakLookahead("4") == 4);
  assert(ParsePeakLookahead("6") == 6);

  const std::deque<int> queued{3, 5, 6, 8, 2, 1};
  assert(PeakLookaheadSlot(queued, 0) == -1);
  assert(PeakLookaheadSlot(queued, 2) == 5);
  assert(PeakLookaheadSlot(queued, 4) == 8);
  assert(PeakLookaheadSlot(queued, 6) == 1);
  assert(PeakLookaheadSlot({3}, 6) == -1);

  const PeakFrame current{100, 25.0};
  assert(FuturePeakFrame(current, {101, 26.0}));
  assert(!FuturePeakFrame(current, {101, 25.0}));
  assert(!FuturePeakFrame(current, {100, 26.0}));
  assert(!FuturePeakFrame(current, {0, 27.0}));
  assert(IsIsolatedPeak(45, 80, 46));
  assert(!IsIsolatedPeak(45, 80, 82));
  assert(!IsIsolatedPeak(45, 46, 45));
}
