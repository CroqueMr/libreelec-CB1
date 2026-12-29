# SPDX-License-Identifier: GPL-2.0-or-later
"""Reject incomplete or inconsistent public trust inputs at build time."""
import base64
import json
from pathlib import Path
import sys
import time

root, identity, version = sys.argv[1:]
key = Path(root).read_text(encoding="ascii").strip().splitlines()[-1]
raw = base64.b64decode(key, validate=True)
if len(raw) != 42 or raw[:2] != b"Ed":
    raise SystemExit("Invalid Minisign recovery public key")
build = json.loads(Path(identity).read_text(encoding="utf-8"))
fields = {"schema", "repo", "target", "id", "sequence", "security_epoch", "protocol", "data_epoch", "built_at"}
if (set(build) != fields or build["schema"] != 1 or build["repo"] != 1388186965
        or build["target"] != "Generic.x86_64" or build["protocol"] != 1 or build["id"] != version
        or any(type(build[field]) is not int or build[field] <= 0 for field in ("sequence", "security_epoch", "data_epoch", "built_at"))
        or build["built_at"] > int(time.time()) + 300):
    raise SystemExit("Invalid secure CB1 build identity")

# R2.0.0 (epoch 2) cannot read profile schemas above 13. This writer can
# persist newer schemas, so rollback needs the saved compatible userdata.
if build["data_epoch"] < 3:
    raise SystemExit("Secure CB1 data_epoch must be at least 3 for this profile writer")

# R3 adds skin selection and Omniphony settings. Require the previous
# version's own snapshot on rollback, even when both use Kodi 22.
if version.startswith("CB1-R3."):
    if build["data_epoch"] < 5:
        raise SystemExit("R3 requires data_epoch 5 or later for profile recovery")
    if build["sequence"] <= 12:
        raise SystemExit("R3 sequence must follow CB1-R2.3.2")
