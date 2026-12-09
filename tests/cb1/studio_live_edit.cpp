#include "cores/VideoPlayer/CB1StudioLiveEdit.h"
#include "cores/VideoPlayer/CB1ToneCurveLibrary.h"
#include <cassert>
using namespace CB1::Studio;
using CB1::ToneCurves::Curve;
int main()
{
  LiveEdit edit;
  using Clock = LiveEdit::Clock;
  const auto t = Clock::now();
  auto draft=std::make_shared<Curve>();
  draft->name="draft";
  auto second=std::make_shared<Curve>(*draft);
  second->name="second";
  assert(!edit.Begin(50,20,4,2,0,0,draft,t)); // Studio is off by default.
  assert(!edit.SetAccess(true));
  assert(edit.Begin(50,20,4,2,0,0,draft,t));
  assert(!edit.Begin(51,20,4,2,0,0,second,t));
  assert(edit.Revise(50,1,60,second,t));
  assert(!edit.Revise(50,1,61,draft,t));
  assert(edit.Frame().profile==second && edit.Frame().revision==60);
  assert(edit.MatchesPresentation(4,10,60,0,60,10));
  assert(!edit.presented); // Onscreen observation is read-only.
  assert(!edit.MatchesPresentation(4,10,59,0,60,10));
  assert(!edit.MatchesPresentation(4,10,60,1,60,10));
  assert(!edit.MatchesPresentation(4,10,60,0,60,0));
  assert(!edit.AwaitingTarget(false));
  assert(!edit.Presented(4,10,59,0,60,10));
  assert(!edit.Presented(4,10,60,1,60,10));
  assert(edit.Presented(4,10,60,0,60,11));
  assert(edit.Compare(50,2,61,false,t) && !edit.Frame().profile);
  assert(!edit.Presented(4,10,61,0,60,12));
  assert(edit.Presented(4,10,61,0,0,12));
  assert(edit.Restore(50,3,62,t) && edit.restoring);
  assert(!edit.Presented(4,10,61,0,0,12));
  assert(edit.Presented(4,10,62,0,0,13));
  assert(edit.finished && !edit.Frame().revision);
  assert(edit.Begin(70,20,4,2,3,7,draft,t));
  assert(edit.Compare(70,1,71,false,t));
  assert(!edit.Presented(4,10,71,0,0,20));
  assert(edit.MatchesPresentation(4,10,71,3,7,19));
  assert(!edit.MatchesPresentation(4,10,71,0,71,19));
  assert(edit.Presented(4,10,71,3,7,20));
  assert(edit.Revise(70,2,72,second,t));
  assert(edit.Check(20,4,t));
  assert(!edit.Check(21,4,t)); // Native selector/new opening wins.
  assert(!edit.Frame().revision);
  assert(edit.Begin(80,20,4,2,0,0,draft,t));
  assert(edit.Check(20,5,t) && edit.suspended); // seek/new generation invalidates stale receipt.
  assert(!edit.Frame().revision);
  assert(edit.AwaitingTarget(false));
  assert(!edit.AwaitingTarget(true));
  assert(!edit.MatchesPresentation(5,10,80,0,80,20));
  assert(!edit.Presented(4,10,80,0,80,20));
  assert(edit.Resume(5,81));
  assert(edit.Frame().revision==81);
  assert(edit.Presented(5,10,81,0,81,21));
  edit.Obsolete();
  assert(edit.Begin(90,20,4,2,0,0,draft,t));
  assert(!edit.Check(20,4,t+std::chrono::seconds(21)));
  assert(!edit.Frame().revision);
  assert(edit.Begin(100,20,4,2,0,0,draft,t));
  assert(!edit.FreezeSave(100,0).profile); // HTTP acceptance alone cannot save live.
  assert(edit.Presented(4,10,100,0,100,31));
  assert(!edit.FreezeSave(100,1).profile);
  auto frozen=edit.FreezeSave(100,0);
  assert(frozen.profile==draft && edit.OwnsSave(100,frozen));
  assert(!edit.FreezeSave(100,0).profile);
  edit.EndSave(100); // Storage failure preserves the adjusted draft.
  assert(edit.Frame().profile==draft && edit.presented==31);
  frozen=edit.FreezeSave(100,0);
  assert(edit.Revise(100,1,101,second,t)); // Latest-wins still applies.
  assert(frozen.profile==draft && !edit.OwnsSave(100,frozen));
  edit.EndSave(100);
  assert(edit.Presented(4,10,101,0,101,32));
  assert(edit.Compare(100,2,102,false,t));
  assert(edit.Presented(4,10,102,0,0,33));
  assert(!edit.FreezeSave(100,2).profile); // Original is not the adjusted draft.
  assert(edit.SetAccess(false)); // Disable and cancellation happen under one owner lock.
  assert(!edit.Active() && !edit.Frame().revision);
  assert(!edit.Begin(110,20,4,2,0,0,draft,t)); // Previously admitted HTTP worker loses.
  assert(!edit.SetAccess(true));
  assert(edit.Begin(110,20,4,2,0,0,draft,t));
}
