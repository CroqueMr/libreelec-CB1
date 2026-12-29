# SPDX-License-Identifier: GPL-2.0-only
"""Build the native layer of Abyss from the same source as Classic."""
from pathlib import Path
import os
import sys

if __name__ == "__main__":
    sys.path.insert(1, str(Path(os.environ["CB1_ABYSS_SOURCE"]).resolve(strict=True)))
    import generate
    generate.build(*map(Path, sys.argv[1:]))
