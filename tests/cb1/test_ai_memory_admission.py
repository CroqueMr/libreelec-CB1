"""Compile the production memory-admission rule with measured #396 budgets."""
from pathlib import Path
import subprocess
import tempfile
import unittest
from test_native_video_source import TREE


class AIMemoryAdmissionTests(unittest.TestCase):
    def test_full_lookahead_or_native(self):
        program = r'''
#include "cores/VideoPlayer/DVDCodecs/Video/HDR10AIMemory.h"
#include <cassert>
int main()
{
  using DVBRIDGE::HDR10AIMemory;
  constexpr uint64_t MiB = 1024 * 1024;
  constexpr uint64_t UHD = 3840ULL * 2176 * 3;
  assert(HDR10AIMemory::Admit(22, 22, UHD, 300 * MiB));
  assert(HDR10AIMemory::Admit(22, 43, UHD, 2000 * MiB));
  assert(!HDR10AIMemory::Admit(22, 79, UHD, 2000 * MiB));
  assert(HDR10AIMemory::Admit(22, 79, UHD, 3000 * MiB));
  assert(HDR10AIMemory::Admit(22, 79, 1920ULL * 1088 * 3, 1000 * MiB));
  assert(!HDR10AIMemory::Admit(22, 79, 0, 4000 * MiB));
  assert(!HDR10AIMemory::Admit(22, 79, UHD, 0));
  assert(!HDR10AIMemory::Admit(22, 79, UINT64_MAX, UINT64_MAX));
}
'''
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            source, binary = root / 'check.cpp', root / 'check'
            source.write_text(program)
            subprocess.run(['c++', '-std=c++20', '-Wall', '-Wextra', '-Werror',
                            '-I' + str(TREE / 'xbmc'), str(source), '-o', str(binary)],
                           check=True)
            subprocess.run([str(binary)], check=True)

    def test_admission_precedes_allocation_and_denial_is_sticky(self):
        source = (TREE / 'xbmc/cores/VideoPlayer/DVDCodecs/Video/VAAPI.cpp').read_text()
        config = source[source.index('bool CDecoder::ConfigVAAPI()'):]
        self.assertLess(config.index('HDR10AIMemory::Admit'), config.index('vaCreateSurfaces('))
        self.assertIn('m_vaapiConfig.maxReferences = nativeCount;', config)
        self.assertIn('state == VAAPI_OPEN && !m_hdr10AIMemoryLimited', source)
        self.assertIn('picture->hdr10AIMemoryLimited = m_hdr10AIMemoryLimited;', source)
