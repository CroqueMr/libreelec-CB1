#include "dialogs/DVPlaybackCurveMenu.h"
#include <cassert>

using namespace CB1::ToneCurves;

int main()
{
  using enum QuickSwitchPage;
  static_assert(QuickSwitchNavigation(Circuits, true, true, ACTION_MOVE_RIGHT) == Curves);
  static_assert(QuickSwitchNavigation(Curves, true, true, ACTION_MOVE_RIGHT) == Upscalers);
  static_assert(QuickSwitchNavigation(Upscalers, true, true, ACTION_MOVE_RIGHT) == Circuits);
  static_assert(QuickSwitchNavigation(Circuits, true, true, ACTION_MOVE_LEFT) == Upscalers);
  static_assert(QuickSwitchNavigation(Upscalers, true, true, ACTION_MOVE_LEFT) == Curves);
  static_assert(QuickSwitchNavigation(Curves, true, true, ACTION_MOVE_LEFT) == Circuits);
  static_assert(QuickSwitchNavigation(Circuits, false, true, ACTION_MOVE_RIGHT) == Upscalers);
  static_assert(QuickSwitchNavigation(Upscalers, false, true, ACTION_MOVE_LEFT) == Circuits);
  static_assert(QuickSwitchNavigation(Circuits, false, false, ACTION_MOVE_RIGHT) == None);
  static_assert(QuickSwitchNavigation(Circuits, true, false, ACTION_MOVE_LEFT) == Curves);
  static_assert(QuickSwitchNavigation(Curves, true, false, ACTION_MOVE_RIGHT) == Circuits);
  static_assert(QuickSwitchNavigation(Curves, false, true, ACTION_NAV_BACK) == Circuits);
  static_assert(QuickSwitchNavigation(Upscalers, true, true, ACTION_NAV_BACK) == None);
  static_assert(QuickSwitchNavigation(Curves, true, true, ACTION_SELECT_ITEM) == None);

  static_assert(CurveMenuCurrent(2, 2));
  static_assert(!CurveMenuCurrent(0, 0));
  static_assert(!CurveMenuCurrent(2, 3));
}
