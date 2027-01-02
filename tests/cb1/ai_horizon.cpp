// SPDX-License-Identifier: GPL-2.0-or-later
#include "cores/VideoPlayer/DVDCodecs/Video/HDR10AIActivation.h"

extern "C"
{
#include "cb1_hdr10_temporal.h"
}

#include <cassert>
#include <initializer_list>

using Activation = DVBRIDGE::HDR10AIActivation;
using Decision = Activation::Decision;

static void CheckHorizon(unsigned boundary)
{
  auto* context = cb1_hdr10_temporal_create();
  assert(context);
  cb1_hdr10_temporal_reset(context, 77, 11);
  const auto push = [context](unsigned picture) {
    cb1_hdr10_descriptor frame{};
    frame.pts = (picture - 1) * 1001.0 / 24000;
    frame.global[0] = 0.1f;
    frame.global[1] = 0.9f;
    frame.global[2] = 0.5f;
    const float motion[1728]{};
    assert(cb1_hdr10_temporal_push(context, &frame, motion, {77, picture, 11}) == CB1_AI_READY);
  };

  Activation state;
  state.Begin(77, 11, 0);
  const cb1_ai_identity first{77, 1, 11};
  cb1_hdr10_temporal_result result{};
  // The first 24 samples only cover 959 ms of presentation timestamps.
  for (unsigned picture = 1; picture <= 24; ++picture)
    push(picture);
  const auto pending = cb1_hdr10_temporal_poll(context, first, &result);
  assert(pending == CB1_AI_PENDING);
  assert(state.Observe(pending, first, 100) == Decision::Wait);
  if (boundary)
    push(boundary);
  else
    cb1_hdr10_temporal_end(context);
  const auto ready = cb1_hdr10_temporal_poll(context, first, &result);
  assert(ready == CB1_AI_READY);
  assert(result.id.stream == first.stream && result.id.picture == first.picture &&
         result.id.revision == first.revision);
  assert(state.Observe(ready, result.id, 1000) == Decision::Prepare);
  assert(state.Presented(first, true));
  assert(!state.TakeFallbackEvent());
  cb1_hdr10_temporal_destroy(&context);
}

int main()
{
  // End of stream, contiguous input, and one missing timestamp.
  for (unsigned boundary : {0u, 25u, 26u})
    CheckHorizon(boundary);

  // Once playing, an unrelated completion must not renew a stalled frame's budget.
  const cb1_ai_identity first{77, 367, 11}, next{77, 368, 11};
  Activation state;
  state.Begin(77, 11, 0);
  assert(state.Observe(CB1_AI_READY, first, 1) == Decision::Prepare);
  assert(state.Presented(first, true));
  assert(state.Observe(CB1_AI_PENDING, next, 100) == Decision::Wait);
  state.AnalysisCompleted({77, 369, 11}, 400);
  assert(state.Observe(CB1_AI_PENDING, next, 1099) == Decision::Wait);
  auto late = state;
  auto onTime = state;
  assert(onTime.Observe(CB1_AI_READY, next, 1100) == Decision::Prepare);
  assert(onTime.Presented(next, true));
  assert(state.Observe(CB1_AI_PENDING, next, 1100) == Decision::Native);
  assert(late.Observe(CB1_AI_READY, next, 1263) == Decision::Native);
  assert(state.TakeFallbackEvent());
  assert(!state.TakeFallbackEvent());
}
