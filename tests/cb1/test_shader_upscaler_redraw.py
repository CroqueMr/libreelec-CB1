"""Check the real shader redrawing policy, including bad nominal frame rates."""
from pathlib import Path
import subprocess
import tempfile
import unittest

from test_native_video_source import TREE, body


class ShaderUpscalerRedraw(unittest.TestCase):
    def test_keep_only_playback_pictures_with_repeated_output(self):
        path = TREE / 'xbmc/cores/VideoPlayer/VideoRenderers/ShaderUpscalerRedraw.h'
        header = path.read_text()
        policy = body(header, 'struct UpscalerRepeat')
        program = r'''
#include <cassert>
#include <cstdint>
struct UpscalerRepeat POLICY;
int main()
{
  UpscalerRepeat known;
  assert(known.Keep(1, 25, 50));
  assert(known.Keep(1, 25, 50));
  assert(known.Keep(2, 25, 50));
  UpscalerRepeat mislabeled;
  assert(!mislabeled.Keep(1, 50, 50));
  assert(mislabeled.Keep(1, 50, 50));
  assert(mislabeled.Keep(2, 50, 50));
  assert(mislabeled.Keep(2, 50, 50));
  assert(mislabeled.Keep(3, 50, 50));
  // One picture shown once is a missed refresh, not a new cadence.
  assert(mislabeled.Keep(4, 50, 50));
  assert(mislabeled.Keep(4, 50, 50));
  for (unsigned id = 5; id < 13; ++id)
    assert(mislabeled.Keep(id, 50, 50));
  assert(!mislabeled.Keep(13, 50, 50));
  assert(!mislabeled.Keep(14, 50, 50));
  // 2-1-2-2-1 refreshes, as after a missed one: every picture stays kept.
  UpscalerRepeat uneven;
  uneven.Keep(1, 59.94f, 59.94f);
  uneven.Keep(1, 59.94f, 59.94f);
  for (unsigned id = 2; id < 60; ++id)
    for (unsigned n = 0; n < (id % 3 ? 2 : 1); ++n)
      assert(uneven.Keep(id, 59.94f, 59.94f));
  UpscalerRepeat fast;
  for (unsigned id = 1; id < 241; ++id)
    assert(!fast.Keep(id, id < 120 ? 50 : 60, id < 120 ? 50 : 60));
  assert(!fast.Keep(241, 50, 60));
}
'''.replace('POLICY', policy)
        with tempfile.TemporaryDirectory() as tmp:
            src = Path(tmp) / 'redraw.cpp'
            exe = Path(tmp) / 'redraw'
            src.write_text(program)
            built = subprocess.run(
                ['c++', '-std=c++20', '-Wall', '-Wextra', '-Werror', str(src), '-o', str(exe)],
                capture_output=True, text=True,
            )
            self.assertEqual(built.returncode, 0, built.stderr)
            ran = subprocess.run([str(exe)], capture_output=True, text=True)
            self.assertEqual(ran.returncode, 0, ran.stderr)
