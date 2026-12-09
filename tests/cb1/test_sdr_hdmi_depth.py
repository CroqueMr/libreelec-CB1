"""Exercise the AMD SDR link guard with the negotiated encoding, depth and gamut."""
import os
from pathlib import Path
import subprocess
import tempfile
import unittest

from test_hdr10_transport import function


@unittest.skipUnless(os.environ.get("CB1_KERNEL_SOURCE"), "matched kernel source required")
class SDRHDMIDepth(unittest.TestCase):
    def test_sdr_depth_and_encoding_preserve_gamut_and_refuse_other_transports(self):
        path = (Path(os.environ["CB1_KERNEL_SOURCE"]) /
                "drivers/gpu/drm/amd/display/amdgpu_dm/amdgpu_dm_dv.c")
        source = path.read_text()
        names = ("amdgpu_dm_hdr10_depth", "amdgpu_dm_sdr_exact_depth", "amdgpu_dm_sdr_depth_supported",
                 "amdgpu_dm_sdr_bt2020_validate", "amdgpu_dm_sdr_bt2020_stream_valid")
        policy = "\n".join(function(source, name) for name in names)
        header = path.with_name("amdgpu_dm.h").read_text()
        connector = path.with_name("amdgpu_dm_connector.c").read_text()
        start = connector.index("\namdgpu_dm_create_validate_stream_for_sink(")
        end = connector.index("\n}", start)
        selector = connector[start:end]
        self.assertIn("amdgpu_dm_sdr_uses_deep_color(dm_state->sdr_bt2020_deep_color)", selector)
        self.assertIn("amdgpu_dm_sdr_is_explicit(dm_state->sdr_bt2020_deep_color) &&\n"
                      "\t    drm_mode_is_420_only(info, drm_mode))\n"
                      "\t\treturn NULL;", selector)
        start = header.index("enum amdgpu_sdr_hdmi_mode {")
        end = header.index("};", start) + len("};")
        policy = "\n".join((header[start:end], function(header, "amdgpu_dm_sdr_uses_deep_color"),
                            function(header, "amdgpu_dm_sdr_is_explicit"),
                            function(header, "amdgpu_dm_sdr_is_ycbcr"), policy))
        driver = r'''
#include <assert.h>
#include <stdbool.h>
#include <errno.h>
typedef unsigned char u8;
typedef unsigned int u32;
#define BIT(n) (1U << (n))
enum dc_color_depth {
  COLOR_DEPTH_888, COLOR_DEPTH_101010, COLOR_DEPTH_111111, COLOR_DEPTH_121212,
  COLOR_DEPTH_141414, COLOR_DEPTH_161616
};
enum { DRM_MODE_CONNECTOR_HDMIA=1, DRM_MODE_CONNECTOR_DisplayPort,
       DRM_MODE_COLORIMETRY_DEFAULT, DRM_MODE_COLORIMETRY_BT2020_RGB,
       DRM_MODE_COLORIMETRY_BT2020_YCC, DRM_MODE_COLORIMETRY_BT709_YCC };
enum { DRM_CONNECTOR_COLOR_FORMAT_RGB444=2, DRM_CONNECTOR_COLOR_FORMAT_YCBCR444,
       DRM_CONNECTOR_COLOR_FORMAT_YCBCR422 };
enum { DRM_OUTPUT_COLOR_FORMAT_YCBCR444=1, DRM_OUTPUT_COLOR_FORMAT_YCBCR422 };
enum { DRM_EDID_HDMI_DC_30=BIT(4), DRM_EDID_HDMI_DC_36=BIT(5), DRM_EDID_HDMI_DC_48=BIT(6) };
enum { SIGNAL_TYPE_HDMI_TYPE_A=1, TRANSFER_FUNCTION_SRGB, TRANSFER_FUNCTION_PQ,
       TRANSFER_FUNCTION_HLG, TRANSFER_FUNCTION_HLG12, TRANSFER_FUNCTION_GAMMA22,
       HDMI_EOTF_TRADITIONAL_GAMMA_SDR };
enum dc_pixel_encoding {
  PIXEL_ENCODING_RGB, PIXEL_ENCODING_YCBCR444, PIXEL_ENCODING_YCBCR422, PIXEL_ENCODING_YCBCR420
};
enum { COLOR_SPACE_SRGB, COLOR_SPACE_SRGB_LIMITED, COLOR_SPACE_2020_RGB_FULLRANGE,
       COLOR_SPACE_2020_RGB_LIMITEDRANGE, COLOR_SPACE_2020_YCBCR_LIMITED,
       COLOR_SPACE_YCBCR709, COLOR_SPACE_YCBCR709_LIMITED };
struct dc_link { int connector_signal; };
struct drm_display_info {
  bool is_hdmi,has_hdmi_infoframe;
  int max_tmds_clock;
  u32 color_formats,edid_hdmi_rgb444_dc_modes,edid_hdmi_ycbcr444_dc_modes;
};
struct drm_connector {
  int connector_type;
  struct drm_display_info display_info;
  struct dc_link* dc_link;
  bool sdr_bt2020_deep_color_property;
};
struct drm_connector_state {
  struct drm_connector* connector;
  bool crtc,hdr_output_metadata,hdr10plus_metadata;
  unsigned max_requested_bpc,colorspace,color_format;
};
struct dm_connector_state {
  struct drm_connector_state base;
  unsigned sdr_bt2020_deep_color,hdr10_deep_color,dv;
};
struct dc_stream_state {
  bool dv_standard,dv_low_latency,dv_native_lldv;
  int signal,phy_pix_clk,output_color_space;
  struct dc_link* link;
  struct { unsigned display_color_depth; enum dc_pixel_encoding pixel_encoding; } timing;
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
  struct drm_connector connector={DRM_MODE_CONNECTOR_HDMIA,{true,true,600000,0,0,0},&link,true};
  struct dm_connector_state state={{&connector,true,false,false,8,DRM_MODE_COLORIMETRY_DEFAULT,0},
                                    AMDGPU_SDR_RGB_8,0,0};
  struct dc_stream_state stream={false,false,false,SIGNAL_TYPE_HDMI_TYPE_A,297000,COLOR_SPACE_SRGB,
                                 &link,{COLOR_DEPTH_888,PIXEL_ENCODING_RGB},{TRANSFER_FUNCTION_SRGB},{false,{0,0}}};
  assert(!amdgpu_dm_sdr_is_explicit(0));
  assert(!amdgpu_dm_sdr_is_explicit(AMDGPU_SDR_BT2020_AUTO));
  for (u8 mode=AMDGPU_SDR_RGB_8; mode<=AMDGPU_SDR_RGB_AUTO; ++mode)
    assert(amdgpu_dm_sdr_is_explicit(mode));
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

  assert(AMDGPU_SDR_YUV444_AUTO == 4 && AMDGPU_SDR_YUV444_8 == 5 &&
         AMDGPU_SDR_YUV444_10 == 6 && AMDGPU_SDR_RGB_AUTO == 7);
  state.sdr_bt2020_deep_color=AMDGPU_SDR_YUV444_AUTO;
  state.base.color_format=DRM_CONNECTOR_COLOR_FORMAT_YCBCR444;
  state.base.colorspace=DRM_MODE_COLORIMETRY_BT709_YCC;
  state.base.max_requested_bpc=12;
  stream.timing.pixel_encoding=PIXEL_ENCODING_YCBCR444;
  stream.timing.display_color_depth=COLOR_DEPTH_888;
  stream.output_color_space=COLOR_SPACE_YCBCR709_LIMITED;
  assert(amdgpu_dm_sdr_bt2020_validate(&state) == -EINVAL);
  connector.display_info.color_formats=BIT(DRM_OUTPUT_COLOR_FORMAT_YCBCR444);
  assert(amdgpu_dm_sdr_bt2020_stream_valid(&state, &stream));
  stream.output_color_space=COLOR_SPACE_YCBCR709;
  assert(!amdgpu_dm_sdr_bt2020_stream_valid(&state, &stream));
  stream.output_color_space=COLOR_SPACE_YCBCR709_LIMITED;

  connector.display_info.edid_hdmi_ycbcr444_dc_modes=DRM_EDID_HDMI_DC_36;
  stream.timing.display_color_depth=COLOR_DEPTH_121212;
  assert(amdgpu_dm_sdr_bt2020_stream_valid(&state, &stream));
  // A candidate reduced from 12 to 10 bpc by TMDS still needs the Y444 10-bit flag.
  connector.display_info.edid_hdmi_rgb444_dc_modes=DRM_EDID_HDMI_DC_30;
  stream.timing.display_color_depth=COLOR_DEPTH_101010;
  assert(!amdgpu_dm_sdr_bt2020_stream_valid(&state, &stream));
  connector.display_info.edid_hdmi_ycbcr444_dc_modes|=DRM_EDID_HDMI_DC_30;
  assert(amdgpu_dm_sdr_bt2020_stream_valid(&state, &stream));
  state.base.max_requested_bpc=8;
  assert(!amdgpu_dm_sdr_bt2020_stream_valid(&state, &stream));

  state.sdr_bt2020_deep_color=AMDGPU_SDR_YUV444_8;
  assert(!amdgpu_dm_sdr_bt2020_stream_valid(&state, &stream));
  stream.timing.display_color_depth=COLOR_DEPTH_888;
  assert(amdgpu_dm_sdr_bt2020_stream_valid(&state, &stream));
  state.sdr_bt2020_deep_color=AMDGPU_SDR_YUV444_10;
  assert(amdgpu_dm_sdr_bt2020_validate(&state) == -EINVAL);
  state.base.max_requested_bpc=10;
  assert(!amdgpu_dm_sdr_bt2020_stream_valid(&state, &stream));
  stream.timing.display_color_depth=COLOR_DEPTH_101010;
  assert(amdgpu_dm_sdr_bt2020_stream_valid(&state, &stream));

  state.base.colorspace=DRM_MODE_COLORIMETRY_BT2020_YCC;
  stream.output_color_space=COLOR_SPACE_2020_YCBCR_LIMITED;
  assert(amdgpu_dm_sdr_bt2020_stream_valid(&state, &stream));
  state.base.color_format=DRM_CONNECTOR_COLOR_FORMAT_YCBCR422;
  assert(amdgpu_dm_sdr_bt2020_validate(&state) == -EINVAL);
  state.base.color_format=DRM_CONNECTOR_COLOR_FORMAT_YCBCR444;
  stream.timing.pixel_encoding=PIXEL_ENCODING_YCBCR422;
  assert(!amdgpu_dm_sdr_bt2020_stream_valid(&state, &stream));
  stream.timing.pixel_encoding=PIXEL_ENCODING_YCBCR444;
  stream.out_transfer_func.tf=TRANSFER_FUNCTION_GAMMA22;
  assert(!amdgpu_dm_sdr_bt2020_stream_valid(&state, &stream));
  stream.out_transfer_func.tf=TRANSFER_FUNCTION_SRGB;
  state.base.colorspace=DRM_MODE_COLORIMETRY_BT2020_RGB;
  assert(amdgpu_dm_sdr_bt2020_validate(&state) == -EINVAL);
  state.base.colorspace=DRM_MODE_COLORIMETRY_BT2020_YCC;
  stream.phy_pix_clk=600001;
  assert(!amdgpu_dm_sdr_bt2020_stream_valid(&state, &stream));
  stream.phy_pix_clk=297000;
  state.base.hdr10plus_metadata=true;
  assert(!amdgpu_dm_sdr_bt2020_stream_valid(&state, &stream));
  state.base.hdr10plus_metadata=false;
  state.dv=true;
  assert(!amdgpu_dm_sdr_bt2020_stream_valid(&state, &stream));
  state.dv=false;
  assert(amdgpu_dm_sdr_bt2020_stream_valid(&state, &stream));

  state.sdr_bt2020_deep_color=AMDGPU_SDR_RGB_AUTO;
  state.base.color_format=DRM_CONNECTOR_COLOR_FORMAT_RGB444;
  state.base.colorspace=DRM_MODE_COLORIMETRY_BT2020_RGB;
  stream.output_color_space=COLOR_SPACE_2020_RGB_FULLRANGE;
  assert(!amdgpu_dm_sdr_bt2020_stream_valid(&state, &stream));
  stream.timing.pixel_encoding=PIXEL_ENCODING_RGB;
  stream.timing.display_color_depth=COLOR_DEPTH_888;
  assert(amdgpu_dm_sdr_bt2020_stream_valid(&state, &stream));
  stream.output_color_space=COLOR_SPACE_2020_RGB_LIMITEDRANGE;
  assert(amdgpu_dm_sdr_bt2020_stream_valid(&state, &stream));
  stream.timing.display_color_depth=COLOR_DEPTH_101010;
  assert(amdgpu_dm_sdr_bt2020_stream_valid(&state, &stream));
  connector.display_info.edid_hdmi_rgb444_dc_modes=0;
  assert(!amdgpu_dm_sdr_bt2020_stream_valid(&state, &stream));
  state.base.colorspace=DRM_MODE_COLORIMETRY_DEFAULT;
  stream.output_color_space=COLOR_SPACE_SRGB_LIMITED;
  stream.timing.display_color_depth=COLOR_DEPTH_888;
  assert(amdgpu_dm_sdr_bt2020_stream_valid(&state, &stream));

  state.sdr_bt2020_deep_color=AMDGPU_SDR_BT2020_AUTO;
  state.base.colorspace=DRM_MODE_COLORIMETRY_BT2020_YCC;
  stream.timing.pixel_encoding=PIXEL_ENCODING_YCBCR422;
  stream.timing.display_color_depth=COLOR_DEPTH_101010;
  stream.output_color_space=COLOR_SPACE_2020_YCBCR_LIMITED;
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
