# SPDX-License-Identifier: MIT
from pathlib import Path
import io
import sys
import tarfile
import tempfile
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "packages/sysutils/cb1-secure-update/source"))
from archive_contract import components

class ArchiveContract(unittest.TestCase):
    def test_extract_only_known_components(self):
        with tempfile.TemporaryDirectory() as tmp:
            base=Path(tmp); archive=base/"release.tar"; out=base/"native";out.mkdir()
            with tarfile.open(archive,"w") as tar:
                for name, body in [("KERNEL",b"kernel"),("SYSTEM",b"system"),("LICENSE",b"license")]:
                    member=tarfile.TarInfo("release/target/"+name);member.size=len(body);tar.addfile(member,io.BytesIO(body))
            expected=components(archive,"release.tar")
            self.assertEqual(expected,components(archive,"release.tar",out,expected))
            self.assertEqual({p.name for p in out.iterdir()},{"KERNEL","SYSTEM"})

    def test_missing_component_refused(self):
        with tempfile.TemporaryDirectory() as tmp:
            archive=Path(tmp)/"release.tar"
            with tarfile.open(archive,"w") as tar:
                member=tarfile.TarInfo("release/target/KERNEL");member.size=1;tar.addfile(member,io.BytesIO(b"a"))
            with self.assertRaises(ValueError): components(archive,"release.tar")

if __name__=="__main__":unittest.main()
