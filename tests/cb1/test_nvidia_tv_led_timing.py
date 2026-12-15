"""Compile the TV-led timing decision from the shipped R620 patch."""
from pathlib import Path
import subprocess
import tempfile
import unittest


class TVLedTiming(unittest.TestCase):
    def test_only_fixed_uhd60_modern_tv_led(self):
        patch = Path(__file__).resolve().parents[2] / (
            "packages/graphics/nvidia-open-kernel-modules/patches/"
            "nvidia-open-kernel-modules-9020-tv-led-fixed-refresh.patch")
        code = "\n".join(line[1:] for line in patch.read_text().splitlines()
                         if line.startswith("+"))
        start = code.index("static NvBool FixedTvLedTiming")
        end = code.index("\n}", start) + 2
        program = """
#include <assert.h>
#include <string.h>
typedef unsigned char NvU8;
typedef int NvBool;
#define nvkms_memcmp memcmp
struct NvKmsHdmiVsifMetadata { unsigned payloadSize; NvU8 payload[27]; };
struct NvKmsKapiDisplayModeTimings {
    unsigned hVisible, vVisible, refreshRate;
    struct { int interlaced; } flags;
};
struct NvKmsKapiHeadModeSetConfig {
    NvBool vrrEnabled;
    struct NvKmsHdmiVsifMetadata hdmiVsifMetadata;
    struct { struct NvKmsKapiDisplayModeTimings timings; } mode;
};
""" + code[start:end] + """
int main(void)
{
    const struct NvKmsKapiHeadModeSetConfig tv = {
        0, {27, {0x46, 0xd0, 0, 2}}, {{3840, 2160, 60000, {0}}}
    };
    assert(FixedTvLedTiming(&tv));
    struct NvKmsKapiHeadModeSetConfig c;
#define EXCLUDE(field, value) do { c = tv; c.field = value; assert(!FixedTvLedTiming(&c)); } while (0)
    EXCLUDE(vrrEnabled, 1);
    EXCLUDE(mode.timings.hVisible, 1920);
    EXCLUDE(mode.timings.vVisible, 1080);
    EXCLUDE(mode.timings.flags.interlaced, 1);
    EXCLUDE(mode.timings.refreshRate, 24000);
    EXCLUDE(mode.timings.refreshRate, 30000);
    EXCLUDE(mode.timings.refreshRate, 120000);
    EXCLUDE(hdmiVsifMetadata.payloadSize, 0);
    EXCLUDE(hdmiVsifMetadata.payloadSize, 24);
    EXCLUDE(hdmiVsifMetadata.payload[0], 0);
    EXCLUDE(hdmiVsifMetadata.payload[3], 3);
    EXCLUDE(hdmiVsifMetadata.payload[26], 1);
}
"""
        with tempfile.TemporaryDirectory() as tmp:
            binary = Path(tmp) / "check"
            subprocess.run(["cc", "-std=c11", "-Wall", "-Wextra", "-Werror",
                            "-x", "c", "-", "-o", binary], input=program, text=True, check=True)
            subprocess.run([binary], check=True)


if __name__ == "__main__":
    unittest.main()
