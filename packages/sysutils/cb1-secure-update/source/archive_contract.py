# SPDX-License-Identifier: GPL-2.0-or-later
"""Read the authenticated LibreELEC tar without extracting arbitrary members."""
import hashlib
import os
from pathlib import Path, PurePosixPath
import tarfile

CHUNK = 1024 * 1024
MAX_FILE = 8 * 1024**3


def describe(path):
    with open(path, "rb") as stream:
        return stream_description(stream)


def stream_description(stream, destination=None, limit=MAX_FILE):
    sha = hashlib.sha256()
    count = 0
    while True:
        block = stream.read(CHUNK)
        if not block:
            break
        count += len(block)
        if count > limit:
            raise ValueError("File exceeds signed size limit")
        sha.update(block)
        if destination is not None:
            destination.write(block)
    return {"bytes": count, "sha256": sha.hexdigest()}


def components(archive, archive_name, destination=None, expected=None):
    """Return KERNEL/SYSTEM descriptions; write only these two regular files."""
    if not archive_name.endswith(".tar") or Path(archive_name).name != archive_name:
        raise ValueError("Invalid signed archive name")
    prefix = archive_name[:-4]
    wanted = {f"{prefix}/target/{name}": name for name in ("KERNEL", "SYSTEM")}
    receipts = {}
    seen = set()
    with tarfile.open(archive, "r:") as tar:
        for member in tar:
            path = PurePosixPath(member.name)
            if (not path.parts or path.parts[0] != prefix or path.is_absolute()
                    or ".." in path.parts or member.name != path.as_posix()
                    or member.name in seen or len(seen) >= 512
                    or not (member.isfile() or member.isdir())):
                raise ValueError("Invalid LibreELEC archive structure")
            seen.add(member.name)
            if member.name not in wanted:
                continue
            name = wanted[member.name]
            if not member.isfile() or not 0 < member.size <= MAX_FILE:
                raise ValueError("Invalid update component")
            target = expected[name.lower()] if expected else None
            if target and member.size != target["bytes"]:
                raise ValueError("Update component size mismatch")
            with tar.extractfile(member) as source:
                if destination is None:
                    result = stream_description(source, limit=member.size)
                else:
                    with (Path(destination) / name).open("xb") as output:
                        result = stream_description(source, output, member.size)
                        output.flush()
                        os.fsync(output.fileno())
            if result["bytes"] != member.size or (target and result != target):
                raise ValueError("Update component integrity check failed")
            receipts[name.lower()] = result
    if set(receipts) != {"kernel", "system"}:
        raise ValueError("Missing KERNEL or SYSTEM")
    return receipts
