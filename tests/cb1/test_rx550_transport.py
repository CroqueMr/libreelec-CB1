"""Check the RX 550 and RX 540X admission and timing limits."""
import os
from pathlib import Path
import subprocess
import tempfile
import unittest

from test_hdr10_transport import function


@unittest.skipUnless(os.environ.get('CB1_KERNEL_SOURCE'), 'matched kernel required')
class RX550Transport(unittest.TestCase):
    def test_polaris_admission_and_cta_timing(self):
        kernel = Path(os.environ['CB1_KERNEL_SOURCE'])
        owner = (kernel / 'drivers/gpu/drm/amd/display/amdgpu_dm/amdgpu_dm_dv.c').read_text()
        code = r'''
#include <assert.h>
#include <stdbool.h>
#include <stdint.h>
typedef uint8_t u8;
#include "drm_dvbridge.h"
#include <stddef.h>
enum { DCE_VERSION_11_2, DCE_VERSION_11_22 };
struct dc_context { int dce_version; struct { unsigned chip_id; } asic_id; };
struct drm_display_mode { int hdisplay, vdisplay, clock, vic; };
static int drm_match_cea_mode(const struct drm_display_mode *mode) { return mode->vic; }
''' + function(owner, 'dv_rx550') + '\n' + function(owner, 'dv_rx550_mode') + r'''
int main(void)
{
    struct dc_context ctx = { DCE_VERSION_11_2, { 0x699f } };
    struct drm_display_mode mode = { 3840, 2160, 296703, 93 };
    assert(dv_rx550(&ctx));
    assert(dv_rx550_mode(&mode, false));
    ctx.asic_id.chip_id = 0x6987;
    assert(dv_rx550(&ctx));

    for (mode.vic = 93; mode.vic <= 95; mode.vic++) {
        mode.clock = 297000;
        assert(dv_rx550_mode(&mode, true));
        assert(!dv_rx550_mode(&mode, false));
        mode.clock = 296703;
        assert(dv_rx550_mode(&mode, true) == (mode.vic != 94));
        assert(dv_rx550_mode(&mode, false) == (mode.vic == 93));
        mode.clock = 296700;
        assert(dv_rx550_mode(&mode, true) == (mode.vic != 94));
        assert(!dv_rx550_mode(&mode, false));
    }
    mode.clock = 297000;
    assert(!dv_rx550_mode(&mode, true));
    mode.vic = 93;
    mode.clock = 296000;
    assert(!dv_rx550_mode(&mode, true));
    mode.clock = 296703;
    mode.hdisplay = 4096;
    assert(!dv_rx550_mode(&mode, true));
    assert(!dv_rx550_mode(&mode, false));
    ctx.asic_id.chip_id = 0x67df;
    assert(!dv_rx550(&ctx));
    ctx.asic_id.chip_id = 0x699f;
    ctx.dce_version = DCE_VERSION_11_22;
    assert(!dv_rx550(&ctx));
    assert(!dv_rx550(NULL));
}
'''
        with tempfile.TemporaryDirectory() as directory:
            source = Path(directory) / 'test.c'
            binary = Path(directory) / 'test'
            source.write_text(code)
            subprocess.run(['cc', '-std=c11', '-Wall', '-Wextra', '-Werror',
                            '-I'+str(kernel/'include/drm'), str(source),
                            '-o', str(binary)], check=True)
            subprocess.run([str(binary)], check=True)
