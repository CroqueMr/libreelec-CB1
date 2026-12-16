#include "windowing/gbm/TVLedEdidRecovery.h"

#include <cassert>

int main()
{
  using Recovery = KODI::WINDOWING::GBM::CTVLedEdidRecovery;
  using Result = Recovery::Result;
  using Cause = Recovery::Cause;
  const Recovery::Owner owner{3, 5, 7};
  const Recovery::Owner next{4, 5, 8};
  const std::vector<uint8_t> good{0x12, 0x34};
  const std::vector<uint8_t> other{0x12, 0x35};
  const std::vector<uint8_t> absent;

  // Permanent TEST refusal has an unchanged valid EDID and never retries.
  Recovery failed;
  failed.Track(owner, 534, 30, good, 1000);
  assert(failed.Begin(Cause::RejectedTest, owner, 1030));
  assert(failed.Inspect(534, 30, good, true, 1040) == Result::Failed);

  // The lookup can see the same sink on a new blob after a brief unplug.
  Recovery test;
  test.Track(owner, 534, 30, good, 1000);
  assert(test.Begin(Cause::RejectedTest, owner, 1030));
  assert(test.Inspect(534, 31, good, true, 1900) == Result::Ready);
  test.Finish();
  assert(!test.Begin(Cause::RejectedTest, owner, 1920));

  // The next film may see the EDID missing after the previous film restored SDR.
  Recovery handoff;
  handoff.Track(owner, 534, 30, good, 1000);
  assert(!handoff.BeginHandoff(next, 1020));
  handoff.FirstPresented(owner, 1100);
  handoff.Stop();
  assert(!handoff.Begin(Cause::RejectedTest, owner, 1120));
  assert(!handoff.PublishedLoss(535, good, 9999));
  assert(handoff.PublishedLoss(534, good, 10000));
  assert(!handoff.PublishedLoss(534, good, 10001));
  assert(!handoff.BeginHandoff(owner, 10005));
  assert(handoff.BeginHandoff(next, 10010));
  assert(handoff.Inspect(534, 0, absent, false, 10020) == Result::Waiting);
  assert(handoff.Inspect(534, 31, good, true, 11000) == Result::Ready);
  handoff.Finish();
  assert(!handoff.BeginHandoff({9, 5, 10}, 11001));
  assert(!handoff.PublishedLoss(534, good, 11001));
  // Admission tracks the newly published blob after the wait.
  handoff = {};
  handoff.Track(next, 534, 31, good, 11001);
  assert(handoff.Begin(Cause::RejectedTest, next, 11002));
  assert(handoff.Inspect(534, 31, good, true, 11003) == Result::Failed);

  Recovery preflight;
  preflight.Track(owner, 534, 30, good, 1000);
  preflight.FirstPresented(owner, 1100);
  assert(preflight.PublishedLoss(534, good, 10000));
  assert(!preflight.BeginHandoff({9, 6, 7}, 10001)); // same processing generation
  preflight.Track(next, 534, 31, good, 11500);
  assert(preflight.BeginHandoff(next, 11790));
  assert(preflight.Inspect(534, 31, good, true, 11800) == Result::Failed);

  // The successful retry can itself briefly withdraw the EDID.
  test.FirstPresented(owner, 1920);
  assert(test.Begin(Cause::Committed, owner, 1960));
  assert(test.Inspect(534, 0, absent, false, 2000) == Result::Waiting);
  assert(test.Inspect(534, 31, good, true, 2500) == Result::Ready);
  test.Finish();

  Recovery unknown;
  unknown.Track(owner, 534, 30, good, 1000);
  assert(unknown.Begin(Cause::RejectedTest, owner, 1030));
  assert(unknown.Inspect(534, UINT64_MAX, absent, false, 1040) == Result::Failed);

  // If Kodi saw an empty EDID, a reused blob ID also works.
  Recovery committed;
  committed.Track(owner, 534, 30, good, 1000);
  committed.FirstPresented(owner, 1010);
  assert(committed.Begin(Cause::Committed, owner, 1040));
  assert(committed.Inspect(534, 0, absent, false, 1100) == Result::Waiting);
  assert(committed.Inspect(534, 30, good, true, 1400) == Result::Ready);
  committed.Finish();
  assert(!committed.Begin(Cause::Committed, owner, 1450));

  // A different sink, timing or cable port cannot inherit the admission.
  for (const int change : {1, 2, 3})
  {
    Recovery changed;
    changed.Track(owner, 534, 30, good, 1000);
    changed.FirstPresented(owner, 1010);
    assert(changed.Begin(Cause::Committed, owner, 1020));
    assert(changed.Inspect(change == 1 ? 535 : 534, 31, change == 2 ? other : good,
                           change != 3, 1300) == Result::Failed);
  }

  Recovery timeout;
  timeout.Track(owner, 534, 30, good, 1000);
  timeout.FirstPresented(owner, 1010);
  assert(timeout.Begin(Cause::Committed, owner, 1100));
  assert(timeout.Inspect(534, 31, good, true, 2901) == Result::Failed);
  assert(!timeout.Begin(Cause::Committed, owner, 2902));

  // #579: the same paused film loses its EDID on AVR wake, 47 minutes
  // after activation. DRM can report a zero blob or no property at all.
  constexpr uint64_t wake = 2856378;
  for (uint64_t missing : {uint64_t{0}, UINT64_MAX})
  {
    Recovery paused;
    paused.Track(owner, 534, 30, good, 1000);
    assert(!paused.UpdatePause(owner, true, wake));
    paused.FirstPresented(owner, 1010);
    assert(!paused.UpdatePause(next, true, wake));
    assert(!paused.UpdatePause({3, 6, 7}, true, wake));
    assert(!paused.UpdatePause(owner, false, wake));
    if (!missing)
      assert(paused.PublishedLoss(534, good, wake));
    assert(paused.UpdatePause(owner, true, wake));
    assert(!paused.BeginHandoff(next, wake + 1));
    assert(paused.Inspect(534, missing, absent, false, wake + 327) == Result::Waiting);
    assert(paused.Inspect(534, 31, good, true, wake + 3008) == Result::Ready);
    paused.Finish();

    // A second standby cycle must not spin for hours or reuse a stale sink.
    assert(paused.UpdatePause(owner, true, wake + 4000));
    constexpr uint64_t resume = wake + 7200000;
    assert(!paused.UpdatePause(owner, true, resume));
    assert(!paused.Polling(resume));
    assert(paused.Inspect(534, missing, absent, false, resume) == Result::Waiting);
    assert(paused.Inspect(535, missing, absent, false, resume) == Result::Failed);
    assert(paused.Inspect(534, 31, other, true, resume) == Result::Failed);
    assert(paused.Inspect(534, 31, good, false, resume) == Result::Failed);
    assert(paused.Inspect(534, 31, absent, false, resume) == Result::Failed);
    assert(paused.Inspect(534, 30, good, true, resume) == Result::Ready);

    assert(paused.UpdatePause(owner, false, resume));
    assert(paused.Polling(resume));
    assert(!paused.UpdatePause(owner, false, resume + 3008));
    assert(paused.Inspect(534, 30, good, true, resume + 3008) == Result::Ready);
    assert(paused.Inspect(534, missing, absent, false, resume + 4999) == Result::Waiting);
    assert(paused.Inspect(534, missing, absent, false, resume + 5000) == Result::Failed);
    paused.Stop();
    assert(!paused.PauseRecovery());
    assert(!paused.UpdatePause(owner, true, resume + 5001));
  }

  Recovery normalCableLoss;
  normalCableLoss.Track(owner, 534, 30, good, 1000);
  assert(!normalCableLoss.Begin(Cause::Committed, owner, 10000));
  assert(!normalCableLoss.Begin(Cause::Committed, next, 1020));
  normalCableLoss.Track(next, 534, 30, good, 1020);
  normalCableLoss.FirstPresented(next, 1040);
  assert(normalCableLoss.Begin(Cause::Committed, next, 1100));
  normalCableLoss.Finish();
  assert(!normalCableLoss.Matches(owner));
  assert(normalCableLoss.IsStale(owner));
  assert(!normalCableLoss.IsStale(next));
}
