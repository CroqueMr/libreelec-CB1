#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-or-later
"""Prepare immutable CB1 release metadata. Signing remains on the maintainer PC."""
import argparse
import datetime
import hashlib
import json
from pathlib import Path
import re
import stat
import sys
import time
import subprocess
import tempfile

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "packages/sysutils/cb1-secure-update/source"))
from archive_contract import components, describe

REPO = 1388186965


def load(path):
    return json.loads(Path(path).read_text(encoding="utf-8"))


def write(path, value):
    # Never overwrite previously signed metadata with a different payload.
    with Path(path).open("x", encoding="utf-8") as output:
        json.dump(value, output, ensure_ascii=False, indent=2)
        output.write("\n")


def kernel_trust(kernel, folder, extractor, expected):
    """Inspect the actual embedded newc initramfs in the Generic kernel."""
    elf, ramfs = folder/"vmlinux", folder/"init-data"
    with elf.open("wb") as target:
        subprocess.run(["bash", extractor, str(kernel)], stdout=target, check=True)
    subprocess.run(["objcopy", "-j", ".init.data", "-O", "binary", str(elf), str(ramfs)], check=True)
    data = ramfs.read_bytes()

    def file(name):
        # The uncompressed initramfs resides within .init.data; unrelated
        # kernel data before and after the CPIO archive is not an entry.
        matches = []
        filename = name.encode() + b"\0"
        for header in re.finditer(rb"070701[0-9a-fA-F]{104}" + re.escape(filename), data):
            start = header.start()
            fields = [int(data[i:i+8], 16) for i in range(start+6, start+110, 8)]
            offset = (header.end()+3) & ~3
            if (start % 4 == 0 and stat.S_ISREG(fields[1]) and fields[11] == len(filename)
                    and 0 < fields[6] <= 1024*1024 and offset+fields[6] <= len(data)):
                matches.append(data[offset:offset+fields[6]])
        if len(matches) != 1:
            raise ValueError(f"Missing or ambiguous initramfs file: {name}")
        return matches[0]

    if file("etc/cb1-update/root.pub") != expected:
        raise ValueError("KERNEL recovery public key differs from SYSTEM")
    if b'if [ "yes" = "yes" ]; then\n    cb1_prepare_secure_update || return 0' not in file("init"):
        raise ValueError("KERNEL does not enable the secure update dispatcher")


def manifest(args):
    archive = Path(args.archive)
    build = load(args.build)
    if build["schema"] != 1 or build["repo"] != REPO or build["protocol"] != 1 or build["target"] != "Generic.x86_64":
        raise ValueError("Build does not embed the secure-update protocol")
    if len(args.commit) != 40 or any(c not in "0123456789abcdef" for c in args.commit):
        raise ValueError("A full source commit is required")
    if args.asset_id <= 0:
        raise ValueError("Use the uploaded draft archive asset ID")
    result = {k: build[k] for k in ("schema", "repo", "target", "id", "sequence", "security_epoch", "protocol", "data_epoch")}
    result.update(version=build["id"], commit=args.commit, key_id=args.key_id,
                  archive={"asset_id": args.asset_id, "name": archive.name, **describe(archive)})
    with tempfile.TemporaryDirectory() as temp:
        folder = Path(temp)
        result.update(components(archive, archive.name, folder))
        def system_file(name):
            return subprocess.check_output(["unsquashfs", "-cat", str(folder/"SYSTEM"), name])
        if json.loads(system_file("usr/share/cb1-update/build.json")) != build:
            raise ValueError("Packaged build identity differs from the signed description")
        root_key = Path(args.root_public).read_bytes()
        if system_file("etc/cb1-update/root.pub") != root_key:
            raise ValueError("Packaged recovery public key differs from the expected trust anchor")
        kernel_trust(folder/"KERNEL", folder, args.extract_vmlinux, root_key)
        for path in ("usr/bin/cb1-update-verify", "usr/bin/minisign", "usr/bin/cb1-update-manager"):
            if not system_file(path):
                raise ValueError("Secure update implementation is absent from SYSTEM")
    write(args.output, result)


def entry(args):
    m = load(args.manifest)
    sig = Path(args.signature)
    if not sig.is_file() or sig.stat().st_size == 0:
        raise ValueError("Detached manifest signature is missing")
    subprocess.run(["minisign", "-V", "-H", "-q", "-p", args.release_public,
                    "-m", args.manifest, "-x", args.signature], check=True)
    r = load(args.public_release)
    if r.get("draft") or not r.get("published_at") or type(r.get("prerelease")) is not bool:
        raise ValueError("Catalogue entries must be published releases or pre-releases")
    assets = {asset["id"]: asset for asset in r["assets"] if asset.get("state") == "uploaded"}
    local = [(args.manifest_asset, Path(args.manifest)), (args.signature_asset, sig)]
    for number, path in local:
        if number not in assets or assets[number]["size"] != path.stat().st_size:
            raise ValueError("Signed metadata is not published in the release")
        if assets[number].get("digest") and assets[number]["digest"] != "sha256:" + describe(path)["sha256"]:
            raise ValueError("Published metadata digest differs from local bytes")
    artifact = assets[m["archive"]["asset_id"]]
    if artifact["name"] != m["archive"]["name"] or artifact["size"] != m["archive"]["bytes"]:
        raise ValueError("Published archive identity differs from signed manifest")
    if artifact.get("digest") and artifact["digest"] != "sha256:" + m["archive"]["sha256"]:
        raise ValueError("Published archive digest differs from signed manifest")
    notes = Path(args.notes).read_text(encoding="utf-8") if args.notes else r.get("body") or ""
    if len(notes.encode("utf-8")) > 16384:
        raise ValueError("Release notes exceed catalogue limit; provide a concise signed summary")
    result = {k: m[k] for k in ("id", "version", "sequence", "security_epoch", "protocol", "data_epoch")}
    result.update(preview=r["prerelease"], date=int(datetime.datetime.fromisoformat(r["published_at"].replace("Z", "+00:00")).timestamp()),
                  github_release_id=r["id"], manifest_asset_id=args.manifest_asset,
                  manifest_sig_asset_id=args.signature_asset, archive_bytes=m["archive"]["bytes"],
                  manifest_sha256=hashlib.sha256(Path(args.manifest).read_bytes()).hexdigest(), notes=notes)
    write(args.output, result)


def catalogue(args):
    policy = load(args.policy)
    now = int(time.time())
    if not 1 <= args.days <= 31 or args.sequence <= 0:
        raise ValueError("Catalogue TTL is 1–31 days and sequence must increase")
    if args.key_id not in {key["id"] for key in policy["keys"]}:
        raise ValueError("Selected release key is not in the recovery policy")
    entries = [load(path) for path in args.entries]
    if len({item["id"] for item in entries}) != len(entries) or len({item["sequence"] for item in entries}) != len(entries):
        raise ValueError("Duplicate release identity or sequence")
    expiry = min(now + args.days * 86400, policy["expires"])
    if expiry <= now:
        raise ValueError("Recovery policy expired")
    write(args.output, {"schema": 1, "repo": REPO, "key_epoch": policy["epoch"], "sequence": args.sequence,
                        "issued": now, "expires": expiry, "key_id": args.key_id, "entries": entries})


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="command", required=True)
    m = sub.add_parser("manifest")
    for key in ("archive", "build", "commit", "key-id", "root-public", "extract-vmlinux", "output"):
        m.add_argument("--"+key, required=True)
    m.add_argument("--asset-id", required=True, type=int)
    e = sub.add_parser("entry")
    for key in ("manifest", "signature", "release-public", "public-release", "output"):
        e.add_argument("--"+key, required=True)
    e.add_argument("--manifest-asset", required=True, type=int)
    e.add_argument("--signature-asset", required=True, type=int)
    e.add_argument("--notes")
    c = sub.add_parser("catalogue")
    for key in ("policy", "key-id", "output"):
        c.add_argument("--"+key, required=True)
    c.add_argument("--sequence", required=True, type=int)
    c.add_argument("--days", type=int, default=30)
    c.add_argument("entries", nargs="+")
    args = parser.parse_args()
    {"manifest": manifest, "entry": entry, "catalogue": catalogue}[args.command](args)

if __name__ == "__main__":
    main()
