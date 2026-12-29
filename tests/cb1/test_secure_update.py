# SPDX-License-Identifier: MIT
"""Native verifier tests; keys and trust state are isolated and disposable."""
import hashlib
import io
import shutil
import shlex
import sys
import tarfile
import json
import os
from pathlib import Path
import subprocess
import tempfile
import time
import unittest
import urllib.error
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[2]
MINISIGN = os.environ.get("CB1_MINISIGN_TEST")
SODIUM = os.environ.get("CB1_SODIUM_PREFIX")
REPO = 1388186965
sys.path.insert(0,str(ROOT/"packages/sysutils/cb1-secure-update/source"))
from manager import Manager, GitHub
from archive_contract import describe

def digest(data):
    return hashlib.sha256(data).hexdigest()

@unittest.skipUnless(MINISIGN and SODIUM, "Set matched Minisign and libsodium test dependencies")
class SecureUpdate(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory()
        cls.addClassCleanup(cls.tmp.cleanup)
        cls.root = Path(cls.tmp.name)
        for name in ("root", "release", "other"):
            subprocess.run([MINISIGN, "-G", "-W", "-p", str(cls.root/(name+".pub")),
                            "-s", str(cls.root/(name+".key"))], check=True, capture_output=True)
        cls.public = (cls.root/"release.pub").read_text().splitlines()[-1]
        cls.binary = cls.root/"verify"
        subprocess.run(["c++", "-std=c++17", "-Wall", "-Wextra", "-Werror", "-O2",
                        "-I"+str(Path(SODIUM)/"include"),
                        '-DCB1_ROOT_KEY_FILE="'+str(cls.root/"root.pub")+'"',
                        '-DCB1_MINISIGN_PATH="'+MINISIGN+'"',
                        str(ROOT/"packages/sysutils/cb1-secure-update/source/verify.cpp"),
                        "-L"+str(Path(SODIUM)/"lib"), "-lsodium", "-o", str(cls.binary)], check=True)

    def sign(self, name, obj, key="release"):
        f=self.bundle/name
        f.write_text(json.dumps(obj, separators=(",", ":")))
        self.sign_raw(f,key)

    def sign_raw(self, f, key="release"):
        subprocess.run([MINISIGN,"-S","-s",str(self.root/(key+".key")),"-m",str(f)],check=True,capture_output=True)

    def setUp(self):
        self.case=tempfile.TemporaryDirectory(dir=self.root)
        self.addCleanup(self.case.cleanup)
        self.folder=Path(self.case.name); self.bundle=self.folder/"bundle"; self.bundle.mkdir()
        self.trust=self.folder/"trust"; self.trust.mkdir()
        self.build=self.folder/"build.json"; self.now=int(time.time())
        self.build.write_text(json.dumps({"schema":1,"repo":REPO,"target":"Generic.x86_64","id":"CB1-R1.4.0","sequence":10,"security_epoch":1,"protocol":1,"data_epoch":1,"built_at":self.now-60}))
        self.policy={"schema":1,"repo":REPO,"epoch":1,"issued":self.now-3600,"security_floor":1,"keys":[{"id":"release","public_key":self.public}],"revoked":[]}
        self.archive=self.bundle/"archive.tar"; self.archive.write_bytes(b"test archive bytes" * 10)
        self.native=self.bundle/"native"; self.native.mkdir()
        (self.native/"KERNEL").write_bytes(b"kernel test bytes")
        (self.native/"SYSTEM").write_bytes(b"system test bytes")
        files=lambda p:{"bytes":p.stat().st_size,"sha256":digest(p.read_bytes())}
        self.manifest={"schema":1,"repo":REPO,"target":"Generic.x86_64","id":"CB1-R1.4.1","version":"CB1-R1.4.1","sequence":11,"security_epoch":1,"protocol":1,"data_epoch":1,"commit":"a"*40,"key_id":"release","archive":{"asset_id":41,"name":"LibreELEC-CB1-R1.4.1.tar",**files(self.archive)},"kernel":files(self.native/"KERNEL"),"system":files(self.native/"SYSTEM")}
        self.catalogue={"schema":1,"repo":REPO,"key_epoch":1,"sequence":1,"issued":self.now-60,"key_id":"release","entries":[]}
        self.write_all()

    def write_all(self):
        self.sign("policy.json",self.policy,"root")
        self.sign("manifest.json",self.manifest,self.manifest["key_id"])
        m=self.manifest
        self.catalogue["entries"]=[{"id":m["id"],"version":m["version"],"sequence":m["sequence"],"security_epoch":m["security_epoch"],"protocol":m["protocol"],"data_epoch":m["data_epoch"],"preview":False,"date":self.now,"manifest_asset_id":42,"manifest_sig_asset_id":43,"github_release_id":44,"archive_bytes":m["archive"]["bytes"],"manifest_sha256":digest((self.bundle/"manifest.json").read_bytes()),"notes":"Test release"}]
        self.sign("catalogue.json",self.catalogue,self.catalogue["key_id"])
        (self.bundle/"request.json").write_text(json.dumps({"id":m["id"],"action":"update" if m["sequence"]>10 else "rollback"}))

    def run_verify(self, command, *args, ok=True):
        p=subprocess.run([str(self.binary),command,str(self.bundle),str(self.trust),str(self.build),*map(str,args)],capture_output=True,text=True)
        self.assertEqual(p.returncode==0,ok,p.stderr+p.stdout)
        return json.loads(p.stdout) if ok else p.stderr

    def manager(self, offline=False):
        with tarfile.open(self.archive,"w") as tar:
            for name in ("KERNEL","SYSTEM"):
                data=(self.native/name).read_bytes()
                member=tarfile.TarInfo(self.manifest["archive"]["name"][:-4]+"/target/"+name)
                member.size=len(data);tar.addfile(member,io.BytesIO(data))
        self.manifest["archive"].update(describe(self.archive));self.write_all()
        fixture=self.bundle
        class Network:
            def catalogue(self, dest, verify_policy):
                for name in ("policy.json", "policy.json.minisig"):
                    shutil.copyfile(fixture/name, dest/name)
                verify_policy(dest)
                for name in ("catalogue.json", "catalogue.json.minisig"):
                    shutil.copyfile(fixture/name, dest/name)
            def published(self): return {44:True}
            def release(self, entry, releases=None):
                if offline: raise OSError("network unavailable")
                return {41,42,43}
            def asset(self, number, dest, limit, exact=None, progress=None):
                if offline: raise OSError("network unavailable")
                path=fixture/{41:"archive.tar",42:"manifest.json",43:"manifest.json.minisig"}[number]
                shutil.copyfile(path,dest)
                if progress: progress(path.stat().st_size,exact)
        userdata=self.folder/"userdata";userdata.mkdir(exist_ok=True)
        (userdata/"guisettings.xml").write_text("profile")
        calls=[]
        manager=Manager(self.folder/"runtime",self.build,userdata,str(self.binary),Network(),lambda *args:calls.append(args))
        return manager,calls

    def test_browse_refreshes_the_versions_and_uses_verified_cache_on_disconnection(self):
        manager, _ = self.manager()
        manager.refresh()
        self.catalogue["sequence"] = 2
        self.sign("catalogue.json", self.catalogue)
        self.assertEqual(manager.browse()["sequence"], 2)

        def disconnected(dest, verify_policy):
            raise urllib.error.URLError("disconnected")

        manager.network.catalogue = disconnected
        self.assertEqual(manager.browse()["sequence"], 2)

    def test_revocation_after_download_prevents_confirmation(self):
        manager, calls = self.manager()
        manager.refresh()
        manager.download(self.manifest["id"], "update")
        self.policy.update(epoch=2, revoked=[self.manifest["id"]])
        self.catalogue["key_epoch"] = 2
        self.write_all()
        self.assertEqual(manager.refresh()["entries"][0]["action"], "")
        with self.assertRaises(ValueError):
            manager.confirm(self.manifest["id"], "update")
        self.assertFalse((manager.base/"pending").exists())
        self.assertEqual(calls, [])

    def test_interrupted_visibility_check_keeps_cached_rollback(self):
        self.manifest.update(id="CB1-R1.3.9", version="CB1-R1.3.9", sequence=9)
        manager, _ = self.manager()
        self.assertEqual(manager.refresh()["sequence"], 1)
        manager.download(self.manifest["id"], "rollback")
        shutil.copytree(manager.base/"ready", manager.base/"cache"/self.manifest["id"])

        self.catalogue["sequence"] = 2
        self.sign("catalogue.json", self.catalogue)
        with patch.object(manager.network, "published", side_effect=urllib.error.URLError("offline")):
            self.assertEqual(manager.browse()["sequence"], 2)
            with patch.object(manager.network, "asset", side_effect=AssertionError("rollback must use cache")):
                self.assertEqual(manager.download(self.manifest["id"], "rollback")["ready"], self.manifest["id"])

        self.assertEqual(manager.refresh()["sequence"], 2)
        self.catalogue["sequence"] = 1
        self.sign("catalogue.json", self.catalogue)
        with self.assertRaisesRegex(ValueError, "Catalogue rollback"):
            manager.refresh()

    def test_signed_withdrawal_survives_interrupted_visibility_check(self):
        manager, _ = self.manager()
        self.assertEqual(len(manager.refresh()["entries"]), 1)
        self.catalogue.update(sequence=2, entries=[])
        self.sign("catalogue.json", self.catalogue)
        with patch.object(manager.network, "published", side_effect=urllib.error.URLError("disconnected")):
            self.assertEqual(manager.browse()["entries"], [])
        self.assertEqual(manager.catalogue()["sequence"], 2)

    def test_offline_catalogue_recovers_from_interrupted_directory_swap(self):
        manager, _ = self.manager()
        original = manager.refresh()
        (manager.base/"catalogue").rename(manager.base/"catalogue.previous")
        with patch.object(manager.network, "catalogue", side_effect=urllib.error.URLError("disconnected")):
            self.assertEqual(manager.browse(), original)
        manager.download(self.manifest["id"], "update")
        self.assertEqual(manager.status()["ready"]["id"], self.manifest["id"])
        self.assertEqual(manager.refresh(), original)
        self.assertFalse((manager.base/"catalogue.previous").exists())

    def test_failed_catalogue_publish_leaves_trusted_sequence_readable(self):
        manager, _ = self.manager()
        manager.refresh()
        self.catalogue["sequence"] = 2
        self.sign("catalogue.json", self.catalogue)
        with patch("manager.publish_directory", side_effect=OSError("interrupted")):
            with self.assertRaisesRegex(OSError, "interrupted"):
                manager.refresh()
        self.assertEqual(manager.catalogue()["sequence"], 1)
        self.assertEqual(manager.refresh()["sequence"], 2)

    def test_refresh_repairs_old_client_with_catalogue_behind_trust(self):
        manager, _ = self.manager()
        manager.refresh()
        self.catalogue["sequence"] = 2
        self.sign("catalogue.json", self.catalogue)
        manager.verify("catalogue", self.bundle)
        with self.assertRaisesRegex(ValueError, "Catalogue rollback"):
            manager.catalogue()
        self.assertEqual(manager.refresh()["sequence"], 2)

    def test_changed_release_requires_fresh_publication_check(self):
        manager, _ = self.manager()
        self.assertEqual(len(manager.refresh()["entries"]), 1)
        self.catalogue["sequence"] = 2
        self.catalogue["entries"][0]["manifest_sig_asset_id"] = 45
        self.sign("catalogue.json", self.catalogue)
        with patch.object(manager.network, "published", side_effect=urllib.error.URLError("offline")):
            self.assertEqual(manager.browse()["entries"], [])

    def test_manager_requires_confirmation_and_preserves_userdata(self):
        manager,calls=self.manager()
        data=manager.refresh();self.assertEqual(len(data["entries"]),1)
        manager.download(self.manifest["id"],"update")
        self.assertFalse((manager.base/"pending").exists())
        self.assertEqual(calls,[])
        manager.confirm(self.manifest["id"],"update")
        self.assertEqual(calls,[("--no-block","start","cb1-update-install.service")])
        manager.install()
        self.assertTrue((manager.base/"pending"/"request.json").is_file())
        self.assertEqual(calls[-2:],[ ("stop","kodi.service"),("--no-block","reboot") ])
        self.assertEqual((manager.userdata/"guisettings.xml").read_text(),"profile")
        self.assertTrue((manager.base/"backups"/"CB1-R1.4.0"/"userdata.tar").is_file())
        manager.verify("boot",manager.base/"pending")

    def docker_volume(self, manager):
        root = manager.userdata/"addon_data/service.system.docker/docker"
        layer = root/"overlay2/layer/diff/etc"
        layer.mkdir(parents=True)
        (layer/"mtab").symlink_to("/proc/mounts")
        os.mkfifo(layer/"pipe")
        volume = root/"volumes/example/_data/record"
        volume.parent.mkdir(parents=True)
        volume.write_bytes(b"live data")
        return volume

    def test_signed_update_skips_docker_storage_but_keeps_settings(self):
        manager, calls = self.manager()
        addon = manager.userdata/"addon_data/service.system.docker"
        (addon/"config").mkdir(parents=True)
        (addon/"config/docker.conf").write_bytes(b"config")
        other = manager.userdata/"addon_data/other/docker"
        other.mkdir(parents=True)
        (other/"settings.xml").write_bytes(b"other")
        size = manager.backup_size()
        volume = self.docker_volume(manager)
        (manager.userdata/"Thumbnails").mkdir()
        (manager.userdata/"Thumbnails/cache").symlink_to(volume)
        self.assertEqual(manager.backup_size(), size)

        manager.refresh()
        manager.download(self.manifest["id"], "update")
        manager.confirm(self.manifest["id"], "update")
        manager.install()
        self.assertEqual(calls[-1], ("--no-block", "reboot"))
        manager.verify("boot", manager.base/"pending")
        with tarfile.open(manager.restore_archive(manager.current())) as archive:
            prefix = "userdata/addon_data/service.system.docker/"
            self.assertEqual(archive.extractfile(prefix+"config/docker.conf").read(), b"config")
            self.assertEqual(archive.extractfile("userdata/addon_data/other/docker/settings.xml").read(), b"other")
            self.assertFalse(any(name.startswith(prefix+"docker") for name in archive.getnames()))
            self.assertNotIn("userdata/Thumbnails", archive.getnames())
        self.assertEqual(volume.read_bytes(), b"live data")

    def test_compatible_rollback_keeps_docker_in_place(self):
        self.manifest.update(id="CB1-R1.3.9", version="CB1-R1.3.9", sequence=9)
        manager, calls = self.manager()
        volume = self.docker_volume(manager)
        inode = volume.stat().st_ino
        manager.refresh()
        manager.download(self.manifest["id"], "rollback")
        manager.confirm(self.manifest["id"], "rollback")
        manager.install()
        pending = manager.base/"pending"
        self.assertFalse((pending/"restore.json").exists())
        self.assertEqual(calls[-1], ("--no-block", "reboot"))
        (pending/"request.json").rename(pending/"installed.json")
        self.build.write_text(json.dumps({**manager.current(), "id": self.manifest["id"], "sequence": 9}))
        manager.postboot()
        self.assertEqual(volume.stat().st_ino, inode)
        self.assertEqual(volume.read_bytes(), b"live data")

    def test_docker_blocks_profile_replacement_before_stopping_kodi(self):
        self.manifest.update(id="CB1-R1.3.9", version="CB1-R1.3.9", sequence=9, data_epoch=2)
        manager, calls = self.manager()
        current = manager.current()
        manager.backup({**current, "id": self.manifest["id"], "data_epoch": 2})
        manager.backup(current)
        fingerprint = manager.status()["saved_profile"]["sha256"]
        manager.refresh()
        manager.download(self.manifest["id"], "rollback")
        volume = self.docker_volume(manager)
        with self.assertRaisesRegex(ValueError, "Docker"):
            manager.confirm(self.manifest["id"], "rollback")
        with self.assertRaisesRegex(ValueError, "Docker"):
            manager.recover_profile(fingerprint)
        with self.assertRaisesRegex(ValueError, "Docker"):
            manager.download(self.manifest["id"], "rollback")
        self.assertEqual(calls, [])
        self.assertIsNone(manager.status()["pending"])
        self.assertEqual(volume.read_bytes(), b"live data")

    def test_docker_created_during_restore_preparation_keeps_rollback_unarmed(self):
        self.manifest.update(id="CB1-R1.3.9", version="CB1-R1.3.9", sequence=9, data_epoch=2)
        manager, calls = self.manager()
        manager.backup({**manager.current(), "id": self.manifest["id"], "data_epoch": 2})
        manager.refresh()
        manager.download(self.manifest["id"], "rollback")
        manager.confirm(self.manifest["id"], "rollback")
        prepare = manager.prepare_restore

        def start_docker(identity, destination):
            prepare(identity, destination)
            self.docker_volume(manager)

        with patch.object(manager, "prepare_restore", side_effect=start_docker):
            with self.assertRaisesRegex(ValueError, "Docker"):
                manager.install()
        self.assertEqual(calls[-1], ("--no-block", "start", "kodi.service"))
        self.assertNotIn(("--no-block", "reboot"), calls)
        self.assertIsNone(manager.status()["pending"])
        self.assertTrue((manager.base/"ready/request.json").is_file())
        self.assertFalse((manager.base/"ready/restore-data").exists())
        data = manager.userdata/"addon_data/service.system.docker/docker"
        self.assertEqual((data/"volumes/example/_data/record").read_bytes(), b"live data")

    def test_docker_appearing_during_saved_profile_restore_does_not_block_kodi(self):
        manager, calls = self.manager()
        manager.backup(manager.current())
        manager.recover_profile(manager.status()["saved_profile"]["sha256"])
        settings = manager.userdata/"guisettings.xml"
        settings.write_text("active profile")
        backup = manager.backup

        def start_docker(current):
            backup(current)
            self.docker_volume(manager)

        with patch.object(manager, "backup", side_effect=start_docker):
            with self.assertRaisesRegex(ValueError, "Docker"):
                manager.install()
        self.assertEqual(calls[-1], ("--no-block", "start", "kodi.service"))
        self.assertIsNone(manager.status()["pending"])
        manager.postboot()
        self.assertEqual(settings.read_text(), "active profile")
        data = manager.userdata/"addon_data/service.system.docker/docker"
        self.assertEqual((data/"volumes/example/_data/record").read_bytes(), b"live data")

    def test_flatpak_cursor_aliases_are_regular_files_in_saved_profile(self):
        manager, _ = self.manager()
        addon = manager.userdata/"addon_data/flatpak.someaddonimworkingon"
        theme = addon/"cursors/hypr-default/cursors"
        theme.mkdir(parents=True)
        (addon/"settings.xml").write_text("unchanged")
        cursor = theme/"left_ptr"
        cursor.write_bytes(b"cursor data" * 1000)
        size = manager.backup_size()
        (theme/"default").symlink_to("left_ptr")
        (theme/"arrow").symlink_to("./default")
        self.assertEqual(manager.backup_size(), size + 2 * (1024 + cursor.stat().st_size))

        manager.refresh()
        manager.download(self.manifest["id"], "update")
        manager.confirm(self.manifest["id"], "update")
        manager.install()
        manager.verify("boot", manager.base/"pending")
        self.assertTrue((theme/"arrow").is_symlink())
        restored = self.folder/"restored"
        manager.prepare_restore(manager.current(), restored)
        self.assertEqual((restored/addon.relative_to(manager.userdata)/"settings.xml").read_text(), "unchanged")
        for name in ("default", "arrow", "left_ptr"):
            item = restored/theme.relative_to(manager.userdata)/name
            self.assertFalse(item.is_symlink())
            self.assertEqual(item.read_bytes(), cursor.read_bytes())

    def test_cursor_alias_exception_stays_inside_flatpak_theme(self):
        manager, calls = self.manager()
        theme = manager.userdata/"addon_data/flatpak.example/cursors/theme/cursors"
        theme.mkdir(parents=True)
        (theme/"pointer").write_bytes(b"cursor")
        (theme/"dir").mkdir()
        (theme.parent/"outside").write_bytes(b"outside")
        for target in ("../outside", str(theme/"pointer"), "dir", "missing", "arrow", "..", "/"):
            with self.subTest(target=target):
                alias = theme/"arrow"
                alias.symlink_to(target)
                with self.assertRaisesRegex(ValueError, "Profile backup"):
                    manager.backup_size()
                with self.assertRaisesRegex(ValueError, "Profile backup"):
                    manager.backup(manager.current())
                alias.unlink()
        for folder in (theme.parent, manager.userdata/"addon_data/other/cursors/theme/cursors"):
            folder.mkdir(parents=True, exist_ok=True)
            (folder/"left_ptr").write_bytes(b"data")
            (folder/"arrow").symlink_to("left_ptr")
            with self.assertRaisesRegex(ValueError, "Profile backup"):
                manager.backup_size()
            (folder/"arrow").unlink()
        self.assertFalse(manager.restore_archive(manager.current()).exists())
        self.assertEqual(calls, [])

    def test_other_unsupported_entries_fail_preflight_and_backup(self):
        manager, calls = self.manager()
        manager.refresh()
        manager.download(self.manifest["id"], "update")
        addon = manager.userdata/"addon_data/service.system.docker"
        addon.mkdir(parents=True)
        for kind in ("symlink", "fifo", "hard link"):
            with self.subTest(kind=kind):
                entry = addon/("docker" if kind == "symlink" else "other")
                if kind == "symlink":
                    entry.symlink_to(self.folder)
                elif kind == "fifo":
                    os.mkfifo(entry)
                else:
                    os.link(manager.userdata/"guisettings.xml", entry)
                with self.assertRaisesRegex(ValueError, "Profile backup"):
                    manager.confirm(self.manifest["id"], "update")
                with self.assertRaisesRegex(ValueError, "Profile backup"):
                    manager.backup(manager.current())
                entry.unlink()
        self.assertEqual(calls, [])
        self.assertFalse(manager.restore_archive(manager.current()).exists())

    def test_offline_verified_cache_remains_usable(self):
        manager,_=self.manager()
        manager.refresh();manager.download(self.manifest["id"],"update")
        cache=manager.base/"cache"/self.manifest["id"]
        shutil.copytree(manager.base/"ready",cache)
        def offline(*args,**kwargs): raise OSError("network unavailable")
        manager.network.asset=offline;manager.network.release=offline
        result=manager.download(self.manifest["id"],"update")
        self.assertEqual(result["ready"],self.manifest["id"])
        self.assertFalse((manager.base/"pending").exists())

    def test_device_restart_cannot_arm_or_cross_an_update_transaction(self):
        manager, calls = self.manager()
        manager.boot_id = lambda: "boot-one"
        manager.refresh(); manager.download(self.manifest["id"], "update")
        with manager.locked(), self.assertRaisesRegex(ValueError, "already running"):
            manager.restart()
        self.assertEqual(manager.restart(), {"restarting": True})
        self.assertTrue((manager.base/"ready"/"request.json").is_file())
        self.assertFalse((manager.base/"pending").exists())
        self.assertTrue(manager.status()["restarting"])
        with self.assertRaisesRegex(ValueError, "restart is already scheduled"):
            manager.confirm(self.manifest["id"], "update")
        manager.boot_id = lambda: "boot-two"
        manager.confirm(self.manifest["id"], "update")
        self.assertEqual(manager.status()["pending"]["state"], "request")
        with self.assertRaisesRegex(ValueError, "already scheduled"):
            manager.download(self.manifest["id"], "update")
        with self.assertRaisesRegex(ValueError, "already scheduled"):
            manager.confirm(self.manifest["id"], "update")
        with self.assertRaisesRegex(ValueError, "already scheduled"):
            manager.restart()
        self.assertEqual(calls, [("--no-block", "reboot"),
                                 ("--no-block", "start", "cb1-update-install.service")])

    def test_discard_preserves_pending_recovery_evidence(self):
        manager, _ = self.manager()
        pending = manager.base/"pending"
        pending.mkdir()
        (pending/"installing.json").write_text('{}')
        for marker in ("", "writing", "write-failed"):
            (pending/"status").write_text(marker)
            self.assertTrue(manager.status()["recovery_required"])
            with self.assertRaisesRegex(ValueError, "recovery image"):
                manager.discard()
            self.assertTrue((pending/"installing.json").is_file())
            self.assertEqual((pending/"status").read_text(), marker)
        (pending/"status").unlink()
        self.assertEqual(manager.discard(), {"discarded": True})

    def test_cancelled_download_never_arms_boot(self):
        manager,calls=self.manager();manager.refresh()
        fetch=manager.network.asset
        def interrupted(number,*args,**kwargs):
            if number==41: raise InterruptedError("cancelled")
            return fetch(number,*args,**kwargs)
        manager.network.asset=interrupted
        with self.assertRaises(InterruptedError):manager.download(self.manifest["id"],"update")
        self.assertFalse((manager.base/"ready").exists());self.assertFalse((manager.base/"pending").exists())
        self.assertEqual(calls,[])

    def test_public_status_filters_unpublished_releases(self):
        manager,_=self.manager()
        original=self.catalogue["entries"][0]
        preview={**original,"id":"CB1-R1.4.2-RC1","version":"CB1-R1.4.2-RC1","sequence":12,"preview":True,"github_release_id":45}
        hidden={**original,"id":"CB1-R1.4.3","version":"CB1-R1.4.3","sequence":13,"github_release_id":46}
        self.catalogue["entries"]=[original,preview,hidden];self.sign("catalogue.json",self.catalogue)
        github = GitHub()
        github._repo = "owner/repository"
        manager.network.published = github.published
        manager.network.release = github.release

        def release(number, preview):
            return {"id": number, "draft": False, "prerelease": preview, "published_at": "2026-12-01T10:00:00Z",
                    "assets": [{"id": asset, "state": "uploaded"} for asset in (41, 42, 43)]}

        for code in (404, 410, 503):
            with self.subTest(code=code):
                missing = urllib.error.HTTPError(f"https://api.github.com/repos/owner/repository/releases/46",
                                                 code, "Unavailable", {}, None)
                with patch.object(github, "get_json", side_effect=[[release(44, False)], release(45, True), missing]):
                    if code == 503:
                        with self.assertRaises(urllib.error.HTTPError):
                            manager.refresh()
                    else:
                        entries = manager.refresh()["entries"]
                        self.assertEqual([(e["id"], e["preview"]) for e in entries],
                                         [(original["id"], False), (preview["id"], True)])

    def test_restore_keeps_current_data_until_backup_is_verified(self):
        manager,_=self.manager()
        current=manager.current();manager.backup(current)
        (manager.userdata/"guisettings.xml").write_text("new settings")
        prepared=manager.base/"restore-data"
        manager.prepare_restore(current,prepared)
        manager.restore({**current,"previous":"userdata-before-restore-test"},prepared)
        self.assertEqual((manager.userdata/"guisettings.xml").read_text(),"profile")
        preserved=list(manager.base.glob("userdata-before-restore-*"))
        self.assertEqual((preserved[0]/"guisettings.xml").read_text(),"new settings")
        backup=manager.base/"backups"/current["id"]/"userdata.tar"
        backup.write_bytes(b"corrupt")
        with self.assertRaises(ValueError):manager.prepare_restore(current,prepared)
        self.assertEqual((manager.userdata/"guisettings.xml").read_text(),"profile")

    def test_restore_can_resume_after_interrupted_directory_rename(self):
        manager,_=self.manager();current=manager.current();manager.backup(current)
        (manager.userdata/"guisettings.xml").write_text("new settings")
        prepared=manager.base/"restore-data"
        manager.prepare_restore(current,prepared)
        old=manager.base/"userdata-before-restore-simulated"
        manager.userdata.rename(old)
        receipt={**current,"previous":old.name}
        manager.restore(receipt,prepared)
        manager.restore(receipt,prepared)
        self.assertEqual((manager.userdata/"guisettings.xml").read_text(),"profile")
        self.assertEqual((old/"guisettings.xml").read_text(),"new settings")

    def test_corrupt_persisted_trust_is_not_reinitialized(self):
        self.run_verify("catalogue")
        state=self.trust/"state.json"
        value=json.loads(state.read_text());value["epoch"]=0;state.write_text(json.dumps(value))
        self.run_verify("catalogue",ok=False)
        self.assertEqual(json.loads(state.read_text())["epoch"],0)

    def test_boot_preparation_uses_real_verifier_before_native_dispatch(self):
        base=self.folder/"boot-store";base.mkdir();(base/"trust").mkdir()
        pending=base/"pending";shutil.copytree(self.bundle,pending)
        flash=self.folder/"flash";flash.mkdir()
        for name in ("KERNEL","SYSTEM"):(flash/name).write_bytes(b"old system")
        source=(ROOT/"packages/sysutils/busybox/scripts/init").read_text()
        fn=source[source.index("cb1_prepare_secure_update() {"):source.index("\ncb1_update_write_failed() {")]
        fn=fn.replace("/usr/bin/cb1-update-verify",shlex.quote(str(self.binary)))
        fn=fn.replace("/sysroot/usr/share/cb1-update/build.json",shlex.quote(str(self.build)))
        fn=fn.replace("/flash/",str(flash)+"/")
        harness=f"CB1_UPDATE_BASE={shlex.quote(str(base))}\nUPDATE_DISABLED=no\nLIVE=no\nIMAGE_KERNEL=KERNEL\nIMAGE_SYSTEM=SYSTEM\nsync() {{ :; }}\n"+fn+"\ncb1_prepare_secure_update\n"
        result=subprocess.run(["sh","-c",harness],capture_output=True,text=True)
        self.assertEqual(result.returncode,0,result.stderr+result.stdout)
        self.assertTrue((pending/"installing.json").exists())
        self.assertFalse((pending/"request.json").exists())
        self.assertEqual({p.name for p in (pending/"native").iterdir()},{"KERNEL","SYSTEM","KERNEL.md5","SYSTEM.md5"})
        self.assertEqual((flash/"KERNEL").read_bytes(),b"old system")
        self.assertEqual((flash/"SYSTEM").read_bytes(),b"old system")

    def test_cache_cleanup_preserves_legacy_cache_of_unknown_order(self):
        manager,_=self.manager();manager.backup(manager.current())
        for number in (7,8,9,10):
            name="CB1-R1.4.0" if number==10 else f"CB1-R1.3.{number}"
            path=manager.base/"cache"/name;path.mkdir()
            (path/"archive.tar").write_bytes(b"old archive")
            (path/"healthy.json").write_text(json.dumps({"id":name,"sequence":number}))
        result=manager.clean()
        self.assertEqual(result["freed_bytes"], 0)
        self.assertEqual({p.name for p in (manager.base/"cache").iterdir()},
                         {"CB1-R1.4.0", "CB1-R1.3.7", "CB1-R1.3.8", "CB1-R1.3.9"})
        self.assertTrue((manager.base/"backups"/"CB1-R1.4.0"/"userdata.tar").exists())

    def test_root_authorizes_release_key_rotation(self):
        self.run_verify("catalogue")
        self.policy["epoch"]=2
        self.policy["keys"]=[{"id":"other","public_key":(self.root/"other.pub").read_text().splitlines()[-1]}]
        self.catalogue["key_epoch"]=2;self.catalogue["key_id"]="other";self.manifest["key_id"]="other"
        self.write_all();self.run_verify("boot")
        self.sign("catalogue.json",self.catalogue,"release")
        self.run_verify("catalogue",ok=False)

    def test_cleanup_keeps_other_archives_if_recorded_predecessor_was_never_cached(self):
        manager, _ = self.manager()
        current = manager.base/"cache"/manager.current()["id"]
        current.mkdir()
        (current/"origin.json").write_text(json.dumps({"id": "CB1-R1.3.8"}))
        alternative = manager.base/"cache"/"CB1-R1.3.9"
        alternative.mkdir()
        (alternative/"archive.tar").write_bytes(b"old archive")
        (alternative/"healthy.json").write_text(json.dumps({"id": alternative.name, "sequence": 9}))
        self.assertEqual(manager.clean()["freed_bytes"], 0)
        self.assertTrue((alternative/"archive.tar").is_file())

    def test_cleanup_keeps_version_left_by_successful_install_after_rollback(self):
        manager, _ = self.manager()
        departed = manager.current()
        unrelated = {**departed, "id": "CB1-R1.4.2", "sequence": 12}
        for build in (departed, unrelated):
            cache = manager.base/"cache"/build["id"]
            cache.mkdir()
            (cache/"archive.tar").write_bytes(b"old archive")
            (cache/"healthy.json").write_text(json.dumps(build))

        manager.refresh()
        manager.download(self.manifest["id"], "update")
        manager.confirm(self.manifest["id"], "update")
        manager.install()
        installed = {**departed, "id": self.manifest["id"], "sequence": self.manifest["sequence"]}
        self.build.write_text(json.dumps(installed))
        (manager.base/"pending"/"installed.json").write_text(json.dumps(installed))
        self.assertEqual(manager.clean()["freed_bytes"], 0)
        with patch("manager.time.sleep"):
            manager.healthy()

        manager.clean()
        self.assertEqual({p.name for p in (manager.base/"cache").iterdir()}, {departed["id"], installed["id"]})

    def test_new_backup_keeps_earlier_settings_for_same_build(self):
        manager, _ = self.manager()
        current = manager.current()
        settings = manager.userdata / "guisettings.xml"
        library = manager.userdata / "cb1-tone-curves.json"
        earlier = {"version": 15, "assignments": {"future-circuit": 42}}
        settings.write_text("settings before rollback")
        library.write_text(json.dumps(earlier))
        manager.backup(current)
        latest = manager.restore_archive(current)
        first = describe(latest)["sha256"]

        settings.write_text("settings after returning")
        library.write_text(json.dumps({"version": 13, "assignments": {}}))
        manager.backup(current)

        prior = manager.base / "backups" / "history" / current["id"] / first / "userdata.tar"
        self.assertTrue(prior.is_file())
        self.assertEqual(describe(prior)["sha256"], first)
        with tarfile.open(prior) as tar:
            self.assertEqual(tar.extractfile("userdata/guisettings.xml").read(), b"settings before rollback")
            self.assertEqual(json.load(tar.extractfile("userdata/cb1-tone-curves.json")), earlier)
        self.assertTrue(manager.matching_backup(current))
        with tarfile.open(latest) as tar:
            self.assertEqual(tar.extractfile("userdata/guisettings.xml").read(), b"settings after returning")

    def test_explicit_profile_recovery_preserves_current_settings(self):
        manager, calls = self.manager()
        current = manager.current()
        settings = manager.userdata / "guisettings.xml"
        profiles = manager.userdata / "cb1-tone-curves.json"
        saved = {"version": 15, "assignments": {"future-circuit": 42}}
        settings.write_text("settings from 2.1")
        profiles.write_text(json.dumps(saved))
        manager.backup(current)
        fingerprint = describe(manager.restore_archive(current))["sha256"]

        settings.write_text("settings kept on upgrade")
        profiles.write_text(json.dumps({"version": 13, "assignments": {}}))
        self.assertEqual(manager.status()["saved_profile"]["sha256"], fingerprint)
        manager.recover_profile(fingerprint)
        self.assertEqual(settings.read_text(), "settings kept on upgrade")
        manager.install()

        self.assertEqual(settings.read_text(), "settings from 2.1")
        self.assertEqual(json.loads(profiles.read_text()), saved)
        with tarfile.open(manager.restore_archive(current)) as archive:
            self.assertEqual(archive.extractfile("userdata/guisettings.xml").read(), b"settings kept on upgrade")
        self.assertEqual(manager.current(), current)
        self.assertNotIn(("--no-block", "reboot"), calls)
        self.assertFalse((manager.base / "pending").exists())

    def test_profile_recovery_resumes_before_kodi_after_interruption(self):
        manager, _ = self.manager()
        settings = manager.userdata / "guisettings.xml"
        manager.backup(manager.current())
        fingerprint = describe(manager.restore_archive(manager.current()))["sha256"]
        settings.write_text("new settings")
        manager.recover_profile(fingerprint)
        with patch.object(manager, "restore", side_effect=OSError("interrupted")):
            with self.assertRaisesRegex(OSError, "interrupted"):
                manager.install()

        self.assertEqual(settings.read_text(), "new settings")
        manager.postboot()
        manager.postboot()
        self.assertEqual(settings.read_text(), "profile")

    def switch_build(self, manager, target, action):
        self.manifest.update(id=target["id"], version=target["id"],
                             sequence=target["sequence"], data_epoch=target["data_epoch"])
        self.catalogue["sequence"] += 1
        self.write_all()
        manager.refresh()
        manager.download(target["id"], action)
        manager.confirm(target["id"], action)
        manager.install()
        pending = manager.base / "pending"
        (pending / "request.json").rename(pending / "installed.json")
        self.build.write_text(json.dumps(target))
        manager.postboot()
        with patch("manager.time.sleep"):
            manager.healthy()

    def test_signed_upgrade_rollback_and_recovery_keep_both_generations(self):
        old = {**json.loads(self.build.read_text()), "id": "CB1-R2.0.0", "data_epoch": 2}
        new = {**old, "id": "CB1-R2.1.0", "sequence": 11, "data_epoch": 3}
        self.build.write_text(json.dumps(old))
        self.manifest.update(id=new["id"], version=new["id"], sequence=11, data_epoch=3)
        manager, _ = self.manager()
        settings = manager.userdata / "guisettings.xml"
        profiles = manager.userdata / "cb1-tone-curves.json"
        rules = manager.userdata / "cb1-profile-rules.json"
        previous_library = {"version": 13, "assignments": {"hdr10-native": 7}}
        new_library = {"version": 15, "assignments": {"future-circuit": 42}}
        new_rules = {"future-circuit": {"mode": "peak", "default": 42}}

        settings.write_text("original 2.0 settings")
        profiles.write_text(json.dumps(previous_library))
        self.switch_build(manager, new, "update")
        self.assertIsNone(manager.status()["saved_profile"])
        settings.write_text("my 2.1 settings")
        profiles.write_text(json.dumps(new_library))
        rules.write_text(json.dumps(new_rules))
        self.switch_build(manager, old, "rollback")
        self.assertEqual(settings.read_text(), "original 2.0 settings")
        self.assertEqual(json.loads(profiles.read_text()), previous_library)
        self.assertFalse(rules.exists())
        settings.write_text("edited in 2.0 after rollback")

        self.switch_build(manager, new, "update")
        self.assertEqual(settings.read_text(), "edited in 2.0 after rollback")
        saved = manager.status()["saved_profile"]
        with self.assertRaisesRegex(ValueError, "changed or are unavailable"):
            manager.recover_profile("0" * 64)
        self.assertIsNone(manager.status()["pending"])
        manager.recover_profile(saved["sha256"])
        manager.install()
        self.assertEqual(settings.read_text(), "my 2.1 settings")
        self.assertEqual(json.loads(profiles.read_text()), new_library)
        self.assertEqual(json.loads(rules.read_text()), new_rules)
        self.assertTrue(manager.matching_backup(old))
        with tarfile.open(manager.restore_archive(new)) as archive:
            updated = archive.extractfile("userdata/guisettings.xml")
            self.assertEqual(updated.read(), b"edited in 2.0 after rollback")

    def test_r3_skin_and_audio_survive_round_trip_to_r232(self):
        old = {**json.loads(self.build.read_text()), "id": "CB1-R2.3.2",
               "sequence": 12, "data_epoch": 4}
        new = {**old, "id": "CB1-R3.0.0", "sequence": 13, "data_epoch": 5}
        self.build.write_text(json.dumps(old))
        manager, _ = self.manager()
        folder = manager.userdata
        settings = folder / "guisettings.xml"
        profiles = folder / "cb1-tone-curves.json"
        profiles.write_text('{"profiles":[{"name":"Cinema"}]}')
        settings.write_text('<settings><setting id="lookandfeel.skin">skin.estuary</setting></settings>')
        previous = settings.read_bytes()

        self.switch_build(manager, new, "update")
        self.assertEqual(settings.read_bytes(), previous)
        self.assertIsNone(manager.status()["saved_profile"])
        changes = {
            "guisettings.xml": b'<settings><setting id="lookandfeel.skin">skin.abyss</setting>'
                               b'<setting id="audiooutput.omniphony">1</setting></settings>',
            "addon_data/skin.abyss/settings.xml": b'<settings><setting id="theme">1</setting></settings>',
            "addon_data/service.cb1.welcome/seen-3.0": b"1",
            "omniphony/speakers-51.yaml": b"layout: 5.1",
            "omniphony/5.1.json": b'{"correction":true}',
            "omniphony/headphones.yaml": b"radius: 87.5",
            "profiles/Guest/omniphony/speakers-71.yaml": b"layout: 7.1",
            "cb1-profile-rules.json": b'{"cinema":{"default":5}}',
        }
        for name, value in changes.items():
            path = folder / name
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(value)
        self.switch_build(manager, old, "rollback")
        self.assertEqual(settings.read_bytes(), previous)
        self.assertEqual(json.loads(profiles.read_text())["profiles"][0]["name"], "Cinema")
        for name in changes.keys() - {"guisettings.xml"}:
            self.assertFalse((folder / name).exists(), name)

        profiles.write_text('{"profiles":[{"name":"Edited in 2.3.2"}]}')
        edited = profiles.read_bytes()
        self.switch_build(manager, new, "update")
        self.assertEqual(profiles.read_bytes(), edited)
        self.assertFalse((folder / "omniphony").exists())
        saved = manager.status()["saved_profile"]
        manager.recover_profile(saved["sha256"])
        manager.install()
        for name, value in changes.items():
            self.assertEqual((folder / name).read_bytes(), value, name)
        self.assertTrue(manager.matching_backup(old))
        with tarfile.open(manager.restore_archive(old)) as archive:
            self.assertEqual(archive.extractfile("userdata/cb1-tone-curves.json").read(), edited)

    def test_r3_rollback_requires_exact_intact_snapshot_before_stopping_kodi(self):
        new = {**json.loads(self.build.read_text()), "id": "CB1-R3.0.0",
               "sequence": 13, "data_epoch": 5}
        self.build.write_text(json.dumps(new))
        old = {**new, "id": "CB1-R2.3.2", "sequence": 12, "data_epoch": 4}
        self.manifest.update(id=old["id"], version=old["id"], sequence=12, data_epoch=4)
        manager, calls = self.manager()
        manager.refresh()
        manager.download(old["id"], "rollback")
        manager.backup({**old, "id": "CB1-R2.3.1", "sequence": 11})
        with self.assertRaisesRegex(ValueError, "matching profile backup"):
            manager.confirm(old["id"], "rollback")
        manager.backup(old)
        manager.confirm(old["id"], "rollback")
        snapshot = manager.restore_archive(old)
        data = snapshot.read_bytes()
        snapshot.write_bytes(data[:-1] + bytes([data[-1] ^ 1]))
        with self.assertRaisesRegex(ValueError, "compatibility changed"):
            manager.install()
        self.assertNotIn(("stop", "kodi.service"), calls)
        self.assertFalse((manager.base / "pending").exists())

    def test_rollback_across_data_epoch_requires_backup(self):
        self.manifest["id"]=self.manifest["version"]="CB1-R1.3.9";self.manifest["sequence"]=9;self.manifest["data_epoch"]=2
        manager,calls=self.manager();manager.refresh();manager.download(self.manifest["id"],"rollback")
        with self.assertRaises(ValueError):manager.confirm(self.manifest["id"],"rollback")
        self.assertEqual(calls,[])
        earlier={**manager.current(),"id":self.manifest["id"],"data_epoch":2,"sequence":9}
        (manager.userdata/"guisettings.xml").write_text("earlier profile")
        manager.backup(earlier)
        (manager.userdata/"guisettings.xml").write_text("current profile")
        manager.confirm(self.manifest["id"],"rollback");manager.install()
        pending=manager.base/"pending";self.assertTrue((pending/"restore.json").exists())
        self.assertTrue((pending/"restore-data"/"guisettings.xml").is_file())
        self.assertEqual((pending/"restore-data"/"guisettings.xml").read_text(),"earlier profile")
        (pending/"request.json").rename(pending/"installed.json")
        self.build.write_text(json.dumps(earlier))
        with patch("manager.tarfile.open",side_effect=AssertionError("Postboot must not extract a profile")):
            manager.postboot()
        self.assertEqual((manager.userdata/"guisettings.xml").read_text(),"earlier profile")
        self.assertEqual((next(manager.base.glob("userdata-before-restore-*"))/"guisettings.xml").read_text(),"current profile")

    def test_rollback_reserves_restored_profile_before_installation(self):
        self.manifest.update(id="CB1-R1.3.9",version="CB1-R1.3.9",sequence=9,data_epoch=2)
        manager,calls=self.manager();manager.refresh();manager.download(self.manifest["id"],"rollback")
        earlier={**manager.current(),"id":self.manifest["id"],"data_epoch":2,"sequence":9}
        (manager.userdata/"large-settings").write_bytes(b"x"*65536)
        manager.backup(earlier)
        (manager.userdata/"large-settings").unlink()
        from manager import RESERVE
        usage=shutil.disk_usage(manager.base)
        with patch("manager.shutil.disk_usage",return_value=usage._replace(free=RESERVE+32768)):
            with self.assertRaisesRegex(ValueError,"space"):
                manager.confirm(self.manifest["id"],"rollback")
        self.assertEqual(calls,[])
        self.assertFalse((manager.base/"pending").exists())

    def test_rollback_preparation_failure_resumes_kodi_without_arming(self):
        self.manifest.update(id="CB1-R1.3.9",version="CB1-R1.3.9",sequence=9,data_epoch=2)
        manager,calls=self.manager();manager.refresh();manager.download(self.manifest["id"],"rollback")
        earlier={**manager.current(),"id":self.manifest["id"],"data_epoch":2,"sequence":9}
        manager.backup(earlier)
        manager.confirm(self.manifest["id"],"rollback")
        with patch.object(manager,"prepare_restore",side_effect=OSError("No space left on device")):
            with self.assertRaises(OSError):
                manager.install()
        self.assertEqual(calls[-2:],[("stop","kodi.service"),("--no-block","start","kodi.service")])
        self.assertFalse((manager.base/"pending").exists())
        self.assertFalse((manager.base/"intent.json").exists())
        self.assertTrue((manager.base/"ready"/"request.json").exists())
        self.assertEqual((manager.userdata/"guisettings.xml").read_text(),"profile")

    def test_rollback_refuses_profile_on_separate_filesystem(self):
        self.manifest.update(id="CB1-R1.3.9",version="CB1-R1.3.9",sequence=9,data_epoch=2)
        manager,calls=self.manager();manager.refresh();manager.download(self.manifest["id"],"rollback")
        earlier={**manager.current(),"id":self.manifest["id"],"data_epoch":2,"sequence":9}
        manager.backup(earlier)
        with tempfile.TemporaryDirectory(dir="/dev/shm") as other:
            manager.userdata=Path(other)/"userdata"
            manager.userdata.mkdir()
            if manager.userdata.stat().st_dev == manager.base.stat().st_dev:
                self.skipTest("Test requires a second filesystem")
            with self.assertRaisesRegex(ValueError,"filesystem"):
                manager.confirm(self.manifest["id"],"rollback")
        self.assertEqual(calls,[])

    def test_rollback_refuses_mounted_profile_on_same_filesystem(self):
        manager,_=self.manager()
        original=Path.read_text
        def fake_mountinfo(path,*args,**kwargs):
            if path == Path("/proc/self/mountinfo"):
                return f"1 0 0:1 / {manager.userdata.resolve()} rw - tmpfs tmpfs rw\n"
            return original(path,*args,**kwargs)
        with patch.object(Path,"read_text",fake_mountinfo):
            with self.assertRaisesRegex(ValueError,"mounted profile"):
                manager.restore_layout()

    def test_higher_security_epoch_requires_root_floor_before_install(self):
        self.manifest["security_epoch"]=2
        self.write_all()
        entry=self.run_verify("catalogue")["entries"][0]
        self.assertEqual(entry["action"],"")
        self.run_verify("boot",ok=False)
        self.policy.update(epoch=2,security_floor=2)
        self.catalogue["key_epoch"]=2
        self.write_all()
        self.run_verify("boot")
        installed=json.loads(self.build.read_text())
        installed.update(id=self.manifest["id"],sequence=11,security_epoch=2)
        self.build.write_text(json.dumps(installed))
        self.assertEqual(self.run_verify("catalogue")["entries"][0]["reason"],"Already installed")
        self.manifest.update(id="CB1-R1.4.2",version="CB1-R1.4.2",sequence=12)
        self.catalogue["sequence"]=2
        self.write_all()
        self.run_verify("boot")

    def test_github_release_status_must_match_signed_catalogue(self):
        entry=self.catalogue["entries"][0]
        release={"id":44,"draft":False,"prerelease":False,"published_at":"2026-12-01T10:00:00Z",
                 "assets":[{"id":i,"state":"uploaded"} for i in (41,42,43)]}
        github=GitHub();self.assertEqual(github.release(entry,{44:release}),{41,42,43})
        release["prerelease"]=True
        with self.assertRaises(ValueError):github.release(entry,{44:release})
        release["draft"]=True;entry["preview"]=True
        with self.assertRaises(ValueError):github.release(entry,{44:release})

    def test_github_release_missing_from_index_is_looked_up_by_signed_id(self):
        entry = self.catalogue["entries"][0]
        release = {"id": 44, "draft": False, "prerelease": False, "published_at": "2026-12-01T10:00:00Z",
                   "assets": [{"id": number, "state": "uploaded"} for number in (41, 42, 43)]}
        github = GitHub()
        github._repo = "owner/repository"
        with patch.object(github, "get_json", return_value=release) as request:
            self.assertEqual(github.release(entry, {}), {41, 42, 43})
            request.assert_called_once_with("https://api.github.com/repos/owner/repository/releases/44")
            request.reset_mock()
            self.assertEqual(github.release(entry, {44: release}), {41, 42, 43})
            request.assert_not_called()
            for fields in ({"draft": True}, {"published_at": None}, {"prerelease": True},
                           {"assets": [{"id": 42, "state": "uploaded"}]}, {"id": 45}):
                with self.subTest(fields=fields):
                    request.return_value = {**release, **fields}
                    with self.assertRaises(ValueError):
                        github.release(entry, {})

    def test_signed_catalogue_and_archive(self):
        result=self.run_verify("catalogue")
        self.assertEqual(result["entries"][0]["action"],"update")
        self.run_verify("release",self.manifest["id"],"update")
        self.run_verify("archive",self.manifest["id"],"update")
        self.run_verify("boot")
        self.assertTrue((self.trust/"state.json").is_file())

    def test_incoming_system_preserves_the_trust_anchor(self):
        target=self.folder/"target"
        (target/"usr/share/cb1-update").mkdir(parents=True)
        (target/"etc/cb1-update").mkdir(parents=True)
        (target/"usr/bin").mkdir(parents=True)
        expected=json.loads(self.build.read_text())
        for field in ("id","sequence","security_epoch","protocol","data_epoch"):
            expected[field]=self.manifest[field]
        (target/"usr/share/cb1-update/build.json").write_text(json.dumps(expected))
        (target/"etc/cb1-update/root.pub").write_bytes((self.root/"root.pub").read_bytes())
        for program in ("cb1-update-verify","minisign","cb1-update-manager"):
            p=target/"usr/bin"/program;p.write_text("test");p.chmod(0o755)
        (self.bundle/"request.json").rename(self.bundle/"installing.json")
        self.run_verify("target",target)
        (target/"etc/cb1-update/root.pub").write_bytes((self.root/"other.pub").read_bytes())
        self.run_verify("target",target,ok=False)

    def test_untrusted_signature_and_modified_archive(self):
        self.sign("catalogue.json", self.catalogue,"other")
        self.run_verify("catalogue",ok=False)
        self.write_all();self.archive.write_bytes(b"different bytes")
        self.run_verify("boot",ok=False)

    def test_modified_component_and_extra_native_file(self):
        (self.native/"KERNEL").write_bytes(b"different bytes")
        self.run_verify("boot",ok=False)
        (self.native/"KERNEL").write_bytes(b"kernel test bytes")
        (self.native/"extra").write_bytes(b"unexpected")
        self.run_verify("boot",ok=False)

    def test_permanent_metadata_after_years_and_without_an_accurate_clock(self):
        old = self.now - 4 * 365 * 86400
        self.policy["issued"] = old
        self.catalogue["issued"] = old
        self.now = old
        self.write_all()
        # A system with an inaccurate future RTC must not poison trust state.
        state = self.trust / "state.json"
        state.write_text(json.dumps({"epoch":1, "policy_sha256":digest((self.bundle/"policy.json").read_bytes()),
                                     "sequence":0, "catalogue_sha256":"", "security_floor":1,
                                     "last_time":old + 100 * 365 * 86400}))
        self.run_verify("boot")
        self.run_verify("boot")
        self.assertNotIn("last_time", json.loads(state.read_text()))

    def test_legacy_expiry_is_not_silently_removed_and_wrong_target_is_refused(self):
        self.catalogue["expires"] = self.now-1
        self.write_all()
        self.run_verify("catalogue", ok=False)
        del self.catalogue["expires"]
        self.manifest["target"] = "other"
        self.write_all()
        self.run_verify("release", self.manifest["id"], "update", ok=False)

    def test_catalogue_stress_remains_monotonic_and_empty_catalogue_withdraws_all(self):
        for sequence in range(1, 41):
            self.catalogue["sequence"] = sequence
            self.sign("catalogue.json", self.catalogue)
            self.run_verify("catalogue")
            if sequence > 1:
                self.sign("catalogue.json", {**self.catalogue, "sequence":sequence-1})
                self.run_verify("catalogue", ok=False)
        self.sign("catalogue.json", {**self.catalogue, "sequence":41, "entries":[]})
        self.assertEqual(self.run_verify("catalogue")["entries"], [])
        self.run_verify("boot", ok=False)

    def test_policy_is_applied_when_catalogue_download_is_interrupted(self):
        manager, _ = self.manager()
        manager.refresh()
        self.policy["epoch"] = 2
        self.policy["revoked"] = [self.manifest["id"]]
        self.sign("policy.json", self.policy, "root")

        def broken_catalogue(dest, verify_policy):
            for name in ("policy.json", "policy.json.minisig"):
                shutil.copyfile(self.bundle/name, dest/name)
            verify_policy(dest)
            raise OSError("catalogue download interrupted")

        manager.network.catalogue = broken_catalogue
        with self.assertRaisesRegex(OSError, "interrupted"):
            manager.refresh()
        state = json.loads((manager.base/"trust/state.json").read_text())
        self.assertEqual(state["epoch"], 2)
        with self.assertRaises(ValueError):
            manager.catalogue()

    def test_monotonic_catalogue_and_same_sequence_different_bytes(self):
        self.run_verify("catalogue")
        self.catalogue["sequence"]=2;self.write_all();self.run_verify("catalogue")
        self.catalogue["sequence"]=1;self.write_all();self.run_verify("catalogue",ok=False)
        self.catalogue["sequence"]=2;self.catalogue["issued"]-=60;self.write_all()
        self.run_verify("catalogue",ok=False)

    def test_revocation_and_explicit_rollback(self):
        self.manifest["sequence"]=9;self.manifest["id"]=self.manifest["version"]="CB1-R1.3.9";self.write_all()
        self.run_verify("release",self.manifest["id"],"update",ok=False)
        self.run_verify("boot")
        self.policy["epoch"]=2;self.policy["revoked"]=[self.manifest["id"]];self.catalogue["key_epoch"]=2;self.write_all()
        self.run_verify("boot",ok=False)
        self.policy["epoch"]=1;self.policy["revoked"]=[];self.catalogue["key_epoch"]=1;self.write_all()
        self.run_verify("catalogue",ok=False)

    def test_security_floor_and_duplicate_json_fields(self):
        self.policy["security_floor"]=2;self.write_all();self.run_verify("boot",ok=False)
        self.policy["epoch"]=2;self.policy["security_floor"]=2;self.catalogue["key_epoch"]=2;self.write_all()
        f=self.bundle/"catalogue.json";f.write_text(f.read_text().replace('"schema":1','"schema":1,"schema":1'));self.sign_raw(f)
        self.run_verify("catalogue",ok=False)

if __name__ == "__main__": unittest.main()
