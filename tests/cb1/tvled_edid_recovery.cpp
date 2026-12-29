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
  handoff.Stop(true);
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

  // An EDID withdrawal spans multiple chapter changes. Keep the initial deadline.
  Recovery chapters;
  chapters.Track(owner, 534, 30, good, 1000);
  chapters.FirstPresented(owner, 1100);
  assert(chapters.PublishedLoss(534, good, 10000));
  assert(chapters.BeginHandoff(next, 10002));
  assert(!chapters.DeferStaleHandoff({5,5,8}, 8, 10286));
  assert(chapters.Matches({5,5,8}));
  assert(chapters.DeferStaleHandoff(next, 8, 10290)); // Older stream.
  assert(!chapters.DeferStaleHandoff({6,5,9}, 9, 10400));
  assert(chapters.DeferStaleHandoff({7,5,8}, 9, 10401)); // Superseded generation.
  assert(chapters.DeferStaleHandoff({8,5,10}, 11, 10402)); // Stale at the renderer.
  assert(!chapters.DeferStaleHandoff({8,6,10}, 10, 10403)); // New output policy.
  assert(chapters.Matches({6,5,9}));
  for (uint64_t i = 0; i < 3; ++i)
    assert(!chapters.DeferStaleHandoff({7+i,5,10+i}, 10+i, 10600+300*i));
  assert(chapters.Matches({9,5,12}));
  assert(chapters.Inspect(534, 0, absent, false, 11790) == Result::Waiting);
  assert(chapters.Inspect(535, 31, good, true, 11791) == Result::Failed);
  assert(chapters.Inspect(534, 31, other, true, 11792) == Result::Failed);
  assert(chapters.Inspect(534, 31, good, false, 11793) == Result::Failed);
  assert(chapters.Inspect(534, 31, good, true, 11799) == Result::Ready);
  assert(!chapters.DeferStaleHandoff({10,5,13}, 13, 11800));
  assert(chapters.Matches({9,5,12}));
  assert(chapters.Inspect(534, 31, good, true, 11800) == Result::Failed);
  chapters.Finish();
  assert(!chapters.BeginHandoff({10,5,13}, 11900));

  // Successful re-admission may keep the existing HDMI mode across the seek.
  chapters = {};
  assert(!chapters.NeedsFirstFrame());
  chapters.Track(next, 534, 31, good, 15000);
  assert(chapters.NeedsFirstFrame());
  chapters.FirstPresented(owner, 15001);
  assert(chapters.NeedsFirstFrame());
  chapters.FirstPresented(next, 15002);
  assert(!chapters.NeedsFirstFrame());
  chapters.Stop(true);
  assert(!chapters.TakeStopCheck(16000));
  assert(chapters.TakeStopCheck(17000) == 534);

  // A missed handoff must not suppress the next distinct EDID withdrawal.
  Recovery missed;
  missed.Track(owner, 534, 30, good, 1000);
  missed.FirstPresented(owner, 1100);
  missed.Stop(true);
  assert(missed.PublishedLoss(534, good, 10000));
  assert(!missed.PublishedLoss(534, good, 11799));
  assert(!missed.BeginHandoff(next, 11800));
  assert(!missed.PublishedLoss(534, absent, 14500));
  assert(!missed.PublishedLoss(535, good, 16000));
  assert(!missed.PublishedLoss(534, other, 17500));
  assert(missed.PublishedLoss(534, good, 20000));
  assert(missed.BeginHandoff(next, 20010));
  assert(missed.Inspect(534, 31, good, true, 20100) == Result::Ready);
  missed.Finish();
  assert(!missed.PublishedLoss(534, good, 24000));

  // Check one second after the GUI returns, even if restoration took two seconds.
  Recovery stopped;
  stopped.Track(owner, 534, 30, good, 1000);
  stopped.Stop(true);
  assert(!stopped.TakeStopCheck(2100));
  stopped.FirstPresented(owner, 2300);
  stopped.Stop(true);
  stopped.Stop(false);
  assert(!stopped.TakeStopCheck(12000));
  assert(!stopped.TakeStopCheck(12999));
  assert(stopped.TakeStopCheck(13000) == 534);
  assert(!stopped.TakeStopCheck(14000));
  stopped.FirstPresented(owner, 14100);
  stopped.Stop(false); // The film switched to player-led before it ended.
  assert(!stopped.TakeStopCheck(15000));
  assert(!stopped.TakeStopCheck(16000));
  stopped.FirstPresented(owner, 17000);
  stopped.Stop(true);
  assert(!stopped.TakeStopCheck(18000));
  assert(!stopped.TakeStopCheck(25000));
  stopped.FirstPresented(owner, 26000);
  stopped.Stop(true);
  assert(!stopped.TakeStopCheck(27000));
  stopped.Track(next, 534, 32, good, 27400);
  assert(!stopped.TakeStopCheck(28000));

  // A short SDR / player-led successor may already have stopped at the check.
  Recovery successor;
  successor.Track(owner, 534, 30, good, 1000);
  successor.FirstPresented(owner, 1100);
  successor.Stop(true);
  assert(!successor.TakeStopCheck(1300));
  successor.CancelStopCheck();
  successor.Stop(false);
  assert(!successor.StopCheckPending() && !successor.TakeStopCheck(2300));

  // Chapter seeks replace the stream key without reactivating the HDMI transport.
  Recovery seeking;
  seeking.Track(owner, 534, 30, good, 1000);
  seeking.FirstPresented(owner, 1100);
  seeking.Track({4, 5, 7}, 534, 30, good, 1800);
  seeking.Track({5, 5, 7}, 534, 30, good, 3000);
  seeking.Stop(true);
  assert(!seeking.TakeStopCheck(5100));
  assert(seeking.TakeStopCheck(6100) == 534);
  seeking.Stop(true);
  assert(!seeking.TakeStopCheck(7100));
  assert(!seeking.TakeStopCheck(8100));

  for (bool samePort : {false, true})
  {
    Recovery changed;
    changed.Track(owner, 534, 30, good, 1000);
    changed.FirstPresented(owner, 1100);
    changed.Track(next, samePort ? 534 : 535, 31, samePort ? other : good, 1500);
    changed.Stop(true);
    assert(!changed.TakeStopCheck(2000));
    assert(!changed.TakeStopCheck(3000));
  }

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
  // The film is on the screen: a converter took 2.3 s to bring the EDID back.
  assert(timeout.Inspect(534, 0, absent, false, 2901) == Result::Waiting);
  assert(timeout.Inspect(534, 31, good, true, 3400) == Result::Ready);
  // With the interrupt lost only a new probe finds it. One a second, none at the end.
  assert(!timeout.TakeProbe(2099));
  assert(timeout.TakeProbe(2100));
  assert(!timeout.TakeProbe(3099));
  assert(timeout.TakeProbe(3105));
  assert(timeout.TakeProbe(6099));
  assert(!timeout.TakeProbe(6100));
  assert(timeout.Inspect(534, 31, good, true, 6100) == Result::Failed);
  assert(!timeout.Begin(Cause::Committed, owner, 6101));
  timeout.Finish();
  assert(!timeout.TakeProbe(9000));
  // A refused TEST keeps its short wait and is never probed.
  Recovery refused;
  refused.Track(owner, 534, 30, good, 1000);
  assert(refused.Begin(Cause::RejectedTest, owner, 1100));
  assert(!refused.TakeProbe(2200));
  assert(refused.Inspect(534, 31, good, true, 2900) == Result::Failed);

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
    paused.Stop(true);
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
