"""Verify the bounded shader cache used by the desktop GL and GLES renderers."""
from pathlib import Path
import subprocess
import tempfile
import unittest

from test_native_video_source import TREE


class NScaleViewportCache(unittest.TestCase):
    def test_alternating_viewports_reuse_both_specializations(self):
        renderer = TREE / 'xbmc/cores/VideoPlayer/VideoRenderers'
        program = r'''
#include "ExternalUpscaler.h"

#include <cassert>
#include <memory>

using namespace KODI::VIDEO::UPSCALER;

struct Scaler
{
  int preset;
  std::optional<ExternalKey> externalKey;
};

int main()
{
  std::array<std::unique_ptr<Scaler>, 2> slots{};
  const ExternalKey thumbnail{23, 0, 1920, 1080, 3072, 1728};
  const ExternalKey fullscreen{23, 0, 1920, 1080, 3840, 2160};
  const ExternalKey smaller{23, 0, 1920, 1080, 2560, 1440};
  const ExternalKey fast{24, 0, 1920, 1080, 3840, 2160};
  int loads = 0;
  auto select = [&](int preset, std::optional<ExternalKey> key) {
    if (!ReuseShaderUpscaler(slots, preset, key))
    {
      slots[0] = std::make_unique<Scaler>(Scaler{preset, key});
      ++loads;
    }
    assert(slots[0]->preset == preset && slots[0]->externalKey == key);
    return slots[0].get();
  };

  auto* thumbnailScaler = select(23, thumbnail);
  assert(!slots[1] && loads == 1);
  auto* fullscreenScaler = select(23, fullscreen);
  for (int i = 0; i < 10; ++i)
  {
    assert(select(23, thumbnail) == thumbnailScaler);
    assert(select(23, fullscreen) == fullscreenScaler);
  }
  assert(loads == 2);
  select(23, smaller);
  assert(select(23, fullscreen) == fullscreenScaler);
  assert(loads == 3);
  select(23, thumbnail);
  assert(loads == 4);

  select(24, fast);
  assert(!slots[1] && loads == 5);
  select(21, std::nullopt);
  select(21, std::nullopt);
  assert(!slots[1] && loads == 6);
}
'''
        with tempfile.TemporaryDirectory() as tmp:
            src = Path(tmp) / 'viewport.cpp'
            exe = Path(tmp) / 'viewport'
            src.write_text(program)
            built = subprocess.run(
                ['c++', '-std=c++20', '-Wall', '-Wextra', '-Werror', '-I' + str(renderer),
                 str(src), '-o', str(exe)], capture_output=True, text=True,
            )
            self.assertEqual(built.returncode, 0, built.stderr)
            ran = subprocess.run([str(exe)], capture_output=True, text=True)
            self.assertEqual(ran.returncode, 0, ran.stderr)
