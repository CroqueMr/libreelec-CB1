
#include "cores/VideoPlayer/CB1ToneCurveColor.h"

#include <cassert>
#include <cmath>

int main()
{
  using CB1::ToneCurves::ResolveSDRSourceColor;

  const auto cinema = ResolveSDRSourceColor(AVCOL_SPC_BT709, AVCOL_PRI_SMPTE431,
                                             AVCOL_TRC_GAMMA28, false);
  assert(cinema && cinema->matrix == PL_COLOR_SYSTEM_BT_709 &&
         cinema->primaries == PL_COLOR_PRIM_DCI_P3 && cinema->transfer == PL_COLOR_TRC_GAMMA28);
  const auto display = ResolveSDRSourceColor(AVCOL_SPC_BT2020_NCL, AVCOL_PRI_SMPTE432,
                                              AVCOL_TRC_IEC61966_2_1, true);
  assert(display && display->matrix == PL_COLOR_SYSTEM_BT_2020_NC &&
         display->primaries == PL_COLOR_PRIM_DISPLAY_P3 && display->transfer == PL_COLOR_TRC_SRGB);


  struct pl_color_space gamma28{};
  gamma28.primaries = cinema->primaries;
  gamma28.transfer = cinema->transfer;
  gamma28.hdr.min_luma = PL_COLOR_HDR_BLACK;
  gamma28.hdr.max_luma = 100;
  float grayRamp[3]{0, 0.5f, 1};
  pl_color_linearize(&gamma28, grayRamp);
  const float normalizedMid = (grayRamp[1] - grayRamp[0]) / (grayRamp[2] - grayRamp[0]);
  assert(std::abs(normalizedMid - std::pow(0.5f, 2.8f)) < 0.0001f);

  const auto* cinemaPrimaries = pl_raw_primaries_get(cinema->primaries);
  const auto* displayPrimaries = pl_raw_primaries_get(display->primaries);
  assert(std::abs(cinemaPrimaries->white.x - 0.314f) < 0.0001f);
  assert(std::abs(displayPrimaries->white.x - 0.3127f) < 0.0001f);

  const auto sd = ResolveSDRSourceColor(AVCOL_SPC_UNSPECIFIED, AVCOL_PRI_UNSPECIFIED,
                                         AVCOL_TRC_UNSPECIFIED, true);
  assert(sd && sd->matrix == PL_COLOR_SYSTEM_BT_601 &&
         sd->primaries == PL_COLOR_PRIM_BT_601_525 && sd->transfer == PL_COLOR_TRC_GAMMA24);
  const auto hd = ResolveSDRSourceColor(AVCOL_SPC_UNSPECIFIED, AVCOL_PRI_UNSPECIFIED,
                                         AVCOL_TRC_UNSPECIFIED, false);
  assert(hd && hd->matrix == PL_COLOR_SYSTEM_BT_709 &&
         hd->primaries == PL_COLOR_PRIM_BT_709 && hd->transfer == PL_COLOR_TRC_GAMMA24);

  const auto partial = ResolveSDRSourceColor(AVCOL_SPC_UNSPECIFIED, AVCOL_PRI_BT470BG,
                                              AVCOL_TRC_GAMMA22, false);
  assert(partial && partial->matrix == PL_COLOR_SYSTEM_BT_709 &&
         partial->primaries == PL_COLOR_PRIM_BT_601_625 && partial->transfer == PL_COLOR_TRC_GAMMA22);
  const auto broadcast = ResolveSDRSourceColor(AVCOL_SPC_SMPTE170M, AVCOL_PRI_SMPTE170M,
                                                AVCOL_TRC_SMPTE170M, false);
  assert(broadcast && broadcast->matrix == PL_COLOR_SYSTEM_BT_601 &&
         broadcast->primaries == PL_COLOR_PRIM_BT_601_525 &&
         broadcast->transfer == PL_COLOR_TRC_BT_1886);

  for (const auto matrix : {AVCOL_SPC_RESERVED, AVCOL_SPC_FCC, AVCOL_SPC_SMPTE240M, AVCOL_SPC_RGB,
                            AVCOL_SPC_BT2020_CL, AVCOL_SPC_ICTCP})
    assert(!ResolveSDRSourceColor(matrix, AVCOL_PRI_UNSPECIFIED, AVCOL_TRC_UNSPECIFIED, false));
  for (const auto primaries : {AVCOL_PRI_RESERVED0, AVCOL_PRI_RESERVED, AVCOL_PRI_NB})
    assert(!ResolveSDRSourceColor(AVCOL_SPC_UNSPECIFIED, primaries, AVCOL_TRC_UNSPECIFIED, true));
  for (const auto transfer : {AVCOL_TRC_RESERVED, AVCOL_TRC_LINEAR, AVCOL_TRC_LOG,
                              AVCOL_TRC_SMPTE2084, AVCOL_TRC_ARIB_STD_B67})
    assert(!ResolveSDRSourceColor(AVCOL_SPC_UNSPECIFIED, AVCOL_PRI_UNSPECIFIED, transfer, false));
}
