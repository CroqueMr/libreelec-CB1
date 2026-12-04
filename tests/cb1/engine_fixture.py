"""Use the matched engine source for source-extracted Kodi fixtures."""
from pathlib import Path
import os
import re

def engine_src():
    return Path(os.environ.get("CB1_TEST_ENGINE", str(Path(__file__).resolve().parents[2] / "CB1"))) / "src"

def native_reference_declaration():
    source = (engine_src() / "dvbridge_policy.h").read_text()
    value = re.search(r"DVBRIDGE_MODE_REFERENCE_COMPACT\s*=\s*(\d+)", source)
    helper = re.search(r"static inline bool dvbridge_mode_native_reference\(int mode\)\s*\{[^}]+\}", source)
    assert value and helper, "Set CB1_TEST_ENGINE to the matched engine with the unified Reference policy"
    return f"constexpr int DVBRIDGE_MODE_REFERENCE_COMPACT={value.group(1)};\n{helper.group(0)}"
