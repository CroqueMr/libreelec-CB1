"""Exercise the AMD SDR link guard with the actual negotiated depth and gamut."""
import os
from pathlib import Path
import subprocess
import tempfile
import unittest

from test_hdr10_transport import function


@unittest.skipUnless(os.environ.get("CB1_KERNEL_SOURCE"), "matched kernel source required")
class SDRHDMIDepth(unittest.TestCase):
    def test_exact_rgb_depth_preserves_gamut_and_refuses_other_transports(self):
        path = (Path(os.environ["CB1_KERNEL_SOURCE"]) /
                "drivers/gpu/drm/amd/display/amdgpu_dm/amdgpu_dm_dv.c")
        source = path.read_text()
        names = ("amdgpu_dm_hdr10_depth", "amdgpu_dm_sdr_rgb_depth", "amdgpu_dm_sdr_bt2020_validate",
                 "amdgpu_dm_sdr_bt2020_stream_valid")
        policy = "\n".join(function(source, name) for name in names)
        header = path.with_name("amdgpu_dm.h").read_text()
        connector = path.with_name("amdgpu_dm_connector.c").read_text()
        start = connector.index("\namdgpu_dm_create_validate_stream_for_sink(")
        end = connector.index("\n}", start)
        selector = connector[start:end]
        self.assertIn("amdgpu_dm_sdr_uses_deep_color(dm_state->sdr_bt2020_deep_color)", selector)
        policy = function(header, "amdgpu_dm_sdr_uses_deep_color") + "\n" + policy
        driver = r'''
#include <assert.h>
#include <stdbool.h>
#include <errno.h>
typedef unsigned char u8;
enum dc_color_depth {
  COLOR_DEPTH_888, COLOR_DEPTH_101010, COLOR_DEPTH_111111, COLOR_DEPTH_121212,
  COLOR_DEPTH_141414, COLOR_DEPTH_161616
};
enum { AMDGPU_SDR_BT2020_AUTO=1, AMDGPU_SDR_RGB_8, AMDGPU_SDR_RGB_10 };
enum { DRM_MODE_CONNECTOR_HDMIA=1, DRM_MODE_CONNECTOR_DisplayPort,
       DRM_MODE_COLORIMETRY_DEFAULT, DRM_MODE_COLORIMETRY_BT2020_RGB,
       DRM_MODE_COLORIMETRY_BT2020_YCC };
enum { SIGNAL_TYPE_HDMI_TYPE_A=1, TRANSFER_FUNCTION_SRGB, TRANSFER_FUNCTION_PQ,
       TRANSFER_FUNCTION_HLG, TRANSFER_FUNCTION_HLG12, TRANSFER_FUNCTION_GAMMA22,
       HDMI_EOTF_TRADITIONAL_GAMMA_SDR };
enum { PIXEL_ENCODING_RGB, PIXEL_ENCODING_YCBCR444, PIXEL_ENCODING_YCBCR422, PIXEL_ENCODING_YCBCR420,
       COLOR_SPACE_SRGB, COLOR_SPACE_SRGB_LIMITED, COLOR_SPACE_2020_RGB_FULLRANGE,
       COLOR_SPACE_2020_RGB_LIMITEDRANGE, COLOR_SPACE_2020_YCBCR_LIMITED };
struct dc_link { int connector_signal; };
struct drm_connector {
  int connector_type;
  struct { bool is_hdmi,has_hdmi_infoframe; int max_tmds_clock; } display_info;
  struct dc_link* dc_link;
  bool sdr_bt2020_deep_color_property;
};
struct drm_connector_state {
  struct drm_connector* connector;
  bool crtc,hdr_output_metadata,hdr10plus_metadata;
  unsigned max_requested_bpc,colorspace;
};
struct dm_connector_state {
  struct drm_connector_state base;
  unsigned sdr_bt2020_deep_color,hdr10_deep_color,dv;
};
struct dc_stream_state {
  bool dv_standard,dv_low_latency,dv_native_lldv;
  int signal,phy_pix_clk,output_color_space;
  struct dc_link* link;
  struct { unsigned display_color_depth,pixel_encoding; } timing;
  struct { int tf; } out_transfer_func;
  struct { bool valid; int sb[2]; } hdr_static_metadata;
};
#define to_amdgpu_dm_connector(x) (x)
static bool dc_is_hdmi_signal(int value) { return value==SIGNAL_TYPE_HDMI_TYPE_A; }
static unsigned amdgpu_dm_dv_transport(const struct dm_connector_state* state) {return state->dv;}
POLICY
int main(void)
{
  struct dc_link link={SIGNAL_TYPE_HDMI_TYPE_A};
  struct drm_connector connector={DRM_MODE_CONNECTOR_HDMIA,{true,true,600000},&link,true};
  struct dm_connector_state state={{&connector,true,false,false,8,DRM_MODE_COLORIMETRY_DEFAULT},
                                    AMDGPU_SDR_RGB_8,0,0};
  struct dc_stream_state stream={false,false,false,SIGNAL_TYPE_HDMI_TYPE_A,297000,COLOR_SPACE_SRGB,
                                 &link,{COLOR_DEPTH_888,PIXEL_ENCODING_RGB},{TRANSFER_FUNCTION_SRGB},{false,{0,0}}};
  assert(!amdgpu_dm_sdr_uses_deep_color(AMDGPU_SDR_RGB_8));
  assert(amdgpu_dm_sdr_uses_deep_color(AMDGPU_SDR_RGB_10));
  assert(amdgpu_dm_sdr_uses_deep_color(AMDGPU_SDR_BT2020_AUTO));
  assert(amdgpu_dm_sdr_bt2020_stream_valid(&state, &stream));
  stream.timing.display_color_depth=COLOR_DEPTH_101010;
  assert(!amdgpu_dm_sdr_bt2020_stream_valid(&state, &stream));
  state.sdr_bt2020_deep_color=AMDGPU_SDR_RGB_10; state.base.max_requested_bpc=10;
  assert(amdgpu_dm_sdr_bt2020_stream_valid(&state, &stream));
  stream.timing.display_color_depth=COLOR_DEPTH_888;
  assert(!amdgpu_dm_sdr_bt2020_stream_valid(&state, &stream));
  stream.timing.display_color_depth=COLOR_DEPTH_101010;
  state.base.colorspace=DRM_MODE_COLORIMETRY_BT2020_RGB;
  assert(!amdgpu_dm_sdr_bt2020_stream_valid(&state, &stream));
  stream.output_color_space=COLOR_SPACE_2020_RGB_FULLRANGE;
  assert(amdgpu_dm_sdr_bt2020_stream_valid(&state, &stream));
  state.sdr_bt2020_deep_color=AMDGPU_SDR_RGB_8; state.base.max_requested_bpc=8;
  stream.timing.display_color_depth=COLOR_DEPTH_888;
  assert(amdgpu_dm_sdr_bt2020_stream_valid(&state, &stream));
  stream.timing.pixel_encoding=PIXEL_ENCODING_YCBCR422;
  assert(!amdgpu_dm_sdr_bt2020_stream_valid(&state, &stream));
  stream.timing.pixel_encoding=PIXEL_ENCODING_RGB;
  state.base.hdr_output_metadata=true;
  assert(!amdgpu_dm_sdr_bt2020_stream_valid(&state, &stream));
  state.base.hdr_output_metadata=false; connector.connector_type=DRM_MODE_CONNECTOR_DisplayPort;
  assert(!amdgpu_dm_sdr_bt2020_stream_valid(&state, &stream));
  connector.connector_type=DRM_MODE_CONNECTOR_HDMIA;
  state.sdr_bt2020_deep_color=AMDGPU_SDR_BT2020_AUTO;
  state.base.max_requested_bpc=16; stream.timing.display_color_depth=COLOR_DEPTH_121212;
  assert(amdgpu_dm_sdr_bt2020_stream_valid(&state, &stream));
}
'''
        with tempfile.TemporaryDirectory() as directory:
            src = Path(directory) / "policy.c"
            src.write_text(driver.replace("POLICY", policy))
            binary = src.with_suffix("")
            subprocess.run(["cc", "-std=c11", "-Wall", "-Wextra", "-Werror", str(src), "-o", str(binary)],
                           check=True)
            subprocess.run([binary], check=True)
