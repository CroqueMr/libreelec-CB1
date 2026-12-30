# SPDX-License-Identifier: MIT
"""Publication checks against the packaged KERNEL and SYSTEM, not source files."""
import importlib.util
import io
import json
import lzma
import os
from pathlib import Path
import shutil
import stat
import subprocess
import sys
import tarfile
import tempfile
import time
import types
import unittest

ROOT = Path(__file__).resolve().parents[2]
KERNEL = os.environ.get("CB1_KERNEL_SOURCE")
TOOLS = ("objcopy", "mksquashfs", "unsquashfs")
SPEC = importlib.util.spec_from_file_location("cb1_release", ROOT/"tools/cb1-update-release.py")
release = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(release)


def newc(entries):
    """A real uncompressed newc fixture for the embedded Linux initramfs."""
    data = bytearray()
    for name, mode, content in [*entries, ("TRAILER!!!", 0, b"")]:
        name = name.encode() + b"\0"
        values = (0, mode, 0, 0, 1, 0, len(content), 0, 0, 0, 0, len(name), 0)
        data.extend(b"070701"+b"".join(f"{value:08x}".encode() for value in values)+name)
        data.extend(b"\0"*((-len(data))%4))
        data.extend(content)
        data.extend(b"\0"*((-len(data))%4))
    return bytes(data)


class BuildProfileCompatibility(unittest.TestCase):
    def test_candidate_requires_rollback_snapshot_for_older_profile_schema(self):
        with tempfile.TemporaryDirectory() as name:
            folder = Path(name)
            identity = folder / "build.json"
            key = ROOT / "config/cb1-release/R2.0.0/cb1-update-root.pub"
            build = json.loads((key.parent / "cb1-update-build.json").read_text())
            build.update(id="CB1-R2.1.0", sequence=build["sequence"] + 1,
                         built_at=int(time.time()))
            validator = ROOT / "packages/sysutils/cb1-secure-update/source/validate_build.py"
            command = [sys.executable, str(validator), str(key), str(identity), build["id"]]

            identity.write_text(json.dumps(build))
            rejected = subprocess.run(command, capture_output=True, text=True)
            self.assertNotEqual(rejected.returncode, 0)
            self.assertIn("data_epoch", rejected.stderr)

            build["data_epoch"] += 1
            identity.write_text(json.dumps(build))
            subprocess.run(command, check=True, capture_output=True)


    def test_r3_rejects_reused_sequence_or_r2_settings_epoch(self):
        key = ROOT / "config/cb1-release/R2.3.1/cb1-update-root.pub"
        build = json.loads((key.parent / "cb1-update-build.json").read_text())
        build.update(id="CB1-R3.0.0", built_at=int(time.time()))
        validator = ROOT / "packages/sysutils/cb1-secure-update/source/validate_build.py"
        with tempfile.TemporaryDirectory() as name:
            identity = Path(name) / "build.json"
            for seq, epoch, error in ((12, 5, "sequence"), (13, 4, "data_epoch"), (13, 5, None)):
                with self.subTest(sequence=seq, epoch=epoch):
                    build.update(sequence=seq, data_epoch=epoch)
                    identity.write_text(json.dumps(build))
                    result = subprocess.run([sys.executable, str(validator), str(key), str(identity),
                                             build["id"]], capture_output=True, text=True)
                    if error:
                        self.assertNotEqual(result.returncode, 0)
                        self.assertIn(error, result.stderr)
                    else:
                        self.assertEqual(result.returncode, 0, result.stderr)


class CatalogueCommand(unittest.TestCase):
    def test_permanent_catalogue_accepts_empty_withdrawal(self):
        with tempfile.TemporaryDirectory() as name:
            folder = Path(name)
            policy = folder/"policy.json"
            output = folder/"catalogue.json"
            root = {"schema":1,"repo":1388186965,"epoch":2,"issued":100,
                    "security_floor":1,"keys":[{"id":"release","public_key":"fixture"}],"revoked":[]}
            policy.write_text(json.dumps(root))
            command = [sys.executable, str(ROOT/"tools/cb1-update-release.py"), "catalogue",
                       "--policy", str(policy), "--key-id", "release", "--sequence", "3"]
            subprocess.run([*command, "--output", str(output)], check=True, capture_output=True)
            result = json.loads(output.read_text())
            self.assertEqual((result["key_epoch"], result["sequence"], result["entries"]), (2, 3, []))
            self.assertNotIn("expires", result)

            root["expires"] = 200
            policy.write_text(json.dumps(root))
            old = folder/"old.json"
            rejected = subprocess.run([*command, "--output", str(old)], capture_output=True)
            self.assertNotEqual(rejected.returncode, 0)
            self.assertFalse(old.exists())


@unittest.skipUnless(KERNEL and all(shutil.which(x) for x in TOOLS), "Requires kernel source and packaging tools")
class ReleaseContract(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)
        system = self.root/"system"
        for folder in ("usr/share/cb1-update", "etc/cb1-update", "usr/bin"):
            (system/folder).mkdir(parents=True)
        build = {"schema":1,"repo":1388186965,"target":"Generic.x86_64","protocol":1,
                 "id":"CB1-TEST","sequence":1,"security_epoch":1,"data_epoch":1,"built_at":int(time.time())}
        self.build = self.root/"build.json"
        self.build.write_text(json.dumps(build))
        shutil.copyfile(self.build, system/"usr/share/cb1-update/build.json")
        self.key = self.root/"root.pub"
        self.key.write_bytes(b"test public key\n")
        shutil.copyfile(self.key, system/"etc/cb1-update/root.pub")
        for name in ("cb1-update-verify","minisign","cb1-update-manager"):
            shutil.copyfile("/bin/true",system/"usr/bin"/name)
            (system/"usr/bin"/name).chmod(0o755)
        self.system = self.root/"SYSTEM"
        subprocess.run(["mksquashfs",str(system),str(self.system),"-noappend","-processors","1","-quiet"],
                       check=True,capture_output=True)

    def fixture(self, public_key, guard=True, programs=True):
        root = self.root
        init = (ROOT/"packages/sysutils/busybox/scripts/init").read_bytes()
        init = init.replace(b"@CB1_SECURE_UPDATE@", b"yes" if guard else b"no")
        ramfs = root/"ramfs"
        entries=[("init",stat.S_IFREG|0o755,init),
                 ("etc/cb1-update/root.pub",stat.S_IFREG|0o644,public_key)]
        if programs:
            for name in ("cb1-update-verify","minisign"):
                entries.append(("usr/bin/"+name,stat.S_IFREG|0o755,Path("/bin/true").read_bytes()))
        ramfs.write_bytes(newc(entries))
        elf = root/"kernel.elf"
        subprocess.run(["objcopy","--add-section",f".init.data={ramfs}",
                        "--set-section-flags",".init.data=alloc,load,data,contents","/bin/true",str(elf)],
                       check=True,capture_output=True)
        archive = root/"CB1-TEST.tar"
        with tarfile.open(archive,"w") as tar:
            data=lzma.compress(elf.read_bytes())
            item=tarfile.TarInfo("CB1-TEST/target/KERNEL");item.size=len(data)
            tar.addfile(item,io.BytesIO(data))
            tar.add(self.system,arcname="CB1-TEST/target/SYSTEM")
        return types.SimpleNamespace(archive=str(archive),build=str(self.build),root_public=str(self.key),
                                     extract_vmlinux=str(Path(KERNEL)/"scripts/extract-vmlinux"),
                                     commit="a"*40,asset_id=1,key_id="test",output=str(root/"manifest.json"))

    def test_matching_packaged_anchor(self):
        args=self.fixture(self.key.read_bytes())
        release.manifest(args)
        self.assertTrue(Path(args.output).is_file())

    def test_mismatched_packaged_anchor(self):
        args=self.fixture(b"different test public key\n")
        with self.assertRaises(ValueError):
            release.manifest(args)
        self.assertFalse(Path(args.output).exists())

    def test_unarmed_packaged_initramfs(self):
        args=self.fixture(self.key.read_bytes(),guard=False)
        with self.assertRaises(ValueError):
            release.manifest(args)
        self.assertFalse(Path(args.output).exists())

    def test_incomplete_packaged_initramfs(self):
        args=self.fixture(self.key.read_bytes(),programs=False)
        with self.assertRaises(ValueError):
            release.manifest(args)
        self.assertFalse(Path(args.output).exists())


if __name__ == "__main__":
    unittest.main()
