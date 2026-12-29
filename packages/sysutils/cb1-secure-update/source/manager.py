#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-or-later
"""One on-demand update transaction owner. The boot verifier is independent."""
import argparse
import contextlib
import fcntl
import json
import os
from pathlib import Path, PurePosixPath
import shutil
import signal
import stat
import subprocess
import sys
import tarfile
import tempfile
import time
import urllib.error
import urllib.parse
import urllib.request

sys.path.insert(0, "/usr/lib/cb1-update")
from archive_contract import CHUNK, components, describe

REPO_ID = 1388186965
API = "https://api.github.com"
REF = "cb1-update-catalogue"
HOSTS = {"api.github.com", "raw.githubusercontent.com", "github.com",
         "release-assets.githubusercontent.com", "objects.githubusercontent.com"}
METADATA = ("policy.json", "policy.json.minisig", "catalogue.json", "catalogue.json.minisig")
LIMIT = 1024 * 1024
RESERVE = 256 * 1024**2
DOCKER_DATA = Path("addon_data/service.system.docker/docker")


class DockerProfileConflict(ValueError):
    """Replacing userdata would detach Docker's live data root."""


def require(condition, message):
    if not condition:
        raise ValueError(message)


def sync_dir(path):
    fd = os.open(path, os.O_RDONLY | os.O_DIRECTORY)
    try:
        os.fsync(fd)
    finally:
        os.close(fd)


def write_json(path, value):
    with tempfile.NamedTemporaryFile(mode="w", dir=path.parent, delete=False) as out:
        name = out.name
        try:
            json.dump(value, out, ensure_ascii=False, separators=(",", ":"))
            out.flush()
            os.fsync(out.fileno())
        except BaseException:
            os.unlink(name)
            raise
    try:
        os.replace(name, path)
        sync_dir(path.parent)
    finally:
        if os.path.exists(name):
            os.unlink(name)


def read_json(path):
    with path.open("r", encoding="utf-8") as source:
        return json.load(source)


def safe_id(value):
    return (isinstance(value, str) and 0 < len(value) <= 128 and value not in (".", "..")
            and all(c.isascii() and (c.isalnum() or c in "._-") for c in value))


def verified_id(value):
    require(safe_id(value), "Invalid release identifier")
    return value


def output(value):
    print(json.dumps(value, ensure_ascii=False), flush=True)


class Redirects(urllib.request.HTTPRedirectHandler):
    max_redirections = 5
    max_repeats = 2

    def redirect_request(self, req, fp, code, msg, headers, newurl):
        allowed_url(newurl)
        return super().redirect_request(req, fp, code, msg, headers, newurl)


def allowed_url(url):
    parsed = urllib.parse.urlsplit(url)
    require(parsed.scheme == "https" and parsed.hostname in HOSTS and not parsed.username
            and not parsed.password and parsed.port in (None, 443), "Unapproved update download destination")


class GitHub:
    def __init__(self):
        self.opener = urllib.request.build_opener(Redirects())
        self._repo = None

    def fetch(self, url, target, limit, exact=None, progress=None, binary=False):
        allowed_url(url)
        headers = {"User-Agent": "LibreELEC-CB1-SecureUpdate/1",
                   "Accept": "application/octet-stream" if binary else "application/vnd.github+json"}
        with self.opener.open(urllib.request.Request(url, headers=headers), timeout=30) as reply:
            allowed_url(reply.geturl())
            length = reply.headers.get("Content-Length")
            if length:
                require(0 < int(length) <= limit and (exact is None or int(length) == exact),
                        "Unexpected update download size")
            count = 0
            with target.open("xb") as stream:
                while True:
                    block = reply.read(CHUNK)
                    if not block:
                        break
                    count += len(block)
                    require(count <= limit, "Update download exceeds size limit")
                    stream.write(block)
                    if progress:
                        progress(count, exact)
                require(count > 0 and (exact is None or count == exact), "Incomplete update download")
                stream.flush()
                os.fsync(stream.fileno())

    def get_json(self, url, limit=LIMIT):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "response.json"
            self.fetch(url, path, limit)
            return read_json(path)

    def repo(self):
        if self._repo is None:
            metadata = self.get_json(f"{API}/repositories/{REPO_ID}")
            name = metadata.get("full_name", "")
            require(metadata.get("id") == REPO_ID and name.count("/") == 1
                    and all(safe_id(part) for part in name.split("/")),
                    "Official update repository identity mismatch")
            self._repo = name
        return self._repo

    def catalogue(self, directory, verify_policy):
        repo = self.repo()
        ref = self.get_json(f"{API}/repos/{repo}/git/ref/heads/{REF}")
        commit = ref["object"]["sha"]
        require(len(commit) == 40 and all(c in "0123456789abcdef" for c in commit),
                "Invalid catalogue revision")
        def fetch(name):
            self.fetch(f"https://raw.githubusercontent.com/{repo}/{commit}/{name}", directory/name,
                       4096 if name.endswith(".minisig") else LIMIT)

        for name in METADATA[:2]:
            fetch(name)
        verify_policy(directory)
        for name in METADATA[2:]:
            fetch(name)

    def published(self):
        releases = {}
        for page in range(1, 5):
            batch = self.get_json(f"{API}/repos/{self.repo()}/releases?per_page=100&page={page}", 8 * LIMIT)
            require(isinstance(batch, list), "Invalid public release list")
            releases.update((release["id"], release) for release in batch)
            if len(batch) < 100:
                break
        return releases

    def release(self, entry, releases=None):
        release_id = entry["github_release_id"]
        release = releases.get(release_id) if releases is not None else None
        if release is None:
            # GitHub's release index can omit an individually accessible release.
            release = self.get_json(f"{API}/repos/{self.repo()}/releases/{int(release_id)}")
        require(release.get("id") == entry["github_release_id"] and not release.get("draft")
                and release.get("prerelease") == entry["preview"] and release.get("published_at"),
                "Release is not published with the signed release status")
        assets = {asset["id"] for asset in release.get("assets", []) if asset.get("state") == "uploaded"}
        require({entry["manifest_asset_id"], entry["manifest_sig_asset_id"]} <= assets,
                "Published release is missing signed metadata")
        return assets

    def asset(self, asset_id, target, limit, exact=None, progress=None):
        require(type(asset_id) is int and asset_id > 0, "Invalid release asset")
        self.fetch(f"{API}/repos/{self.repo()}/releases/assets/{asset_id}", target, limit, exact, progress, binary=True)


def publish_directory(source, destination):
    """Publish a directory atomically; preserve the previous contents until committed."""
    previous = destination.with_name(destination.name + ".previous")
    if previous.exists():
        if destination.exists():
            shutil.rmtree(previous)
        else:
            os.replace(previous, destination)
        sync_dir(destination.parent)
    if destination.exists():
        os.replace(destination, previous)
    try:
        os.replace(source, destination)
        sync_dir(destination.parent)
    except BaseException:
        if previous.exists() and not destination.exists():
            os.replace(previous, destination)
        raise
    if previous.exists():
        shutil.rmtree(previous)
        sync_dir(destination.parent)


class Manager:
    def __init__(self, base=Path("/storage/.cb1-update"),
                 build=Path("/usr/share/cb1-update/build.json"),
                 userdata=Path("/storage/.kodi/userdata"),
                 verifier="/usr/bin/cb1-update-verify", network=None, service=None):
        self.base, self.build, self.userdata, self.verifier = base, build, userdata, verifier
        self.network = network or GitHub()
        self.service = service or (lambda *args: subprocess.run(["/usr/bin/systemctl", *args], check=True))
        self.base.mkdir(mode=0o700, parents=True, exist_ok=True)
        for name in ("trust", "backups", "cache", "failed"):
            (base/name).mkdir(mode=0o700, exist_ok=True)

    @contextlib.contextmanager
    def locked(self, blocking=False):
        with (self.base/"transaction.lock").open("a") as lock:
            try:
                fcntl.flock(lock, fcntl.LOCK_EX | (0 if blocking else fcntl.LOCK_NB))
            except BlockingIOError:
                raise ValueError("An update operation is already running") from None
            yield

    def verify(self, command, folder, *args):
        proc = subprocess.run([self.verifier, command, str(folder), str(self.base/"trust"),
                               str(self.build), *args], text=True, capture_output=True, timeout=1800)
        require(proc.returncode == 0, proc.stderr.strip()[:500] or "Update verification failed")
        return json.loads(proc.stdout)

    def current(self):
        return read_json(self.build)

    def restarting(self):
        try:
            return (self.base/"restart-boot-id").read_text() == self.boot_id()
        except FileNotFoundError:
            return False

    @staticmethod
    def boot_id():
        return Path("/proc/sys/kernel/random/boot_id").read_text().strip()

    def require_idle_transaction(self):
        require(not self.restarting(), "Device restart is already scheduled")
        require(not any((self.base/name).exists() for name in ("intent.json", "pending", "profile-restore")),
                "An update transaction is already scheduled")

    def refresh(self):
        with self.locked(), tempfile.TemporaryDirectory(dir=self.base) as tmp:
            try:
                previous = {entry["id"]: entry for entry in self.catalogue()["entries"]}
            except (OSError, ValueError):
                previous = {}
            folder = Path(tmp)/"catalogue"
            folder.mkdir()
            self.network.catalogue(folder, lambda bundle: self.verify("policy", bundle))
            data = self.verify("catalogue-preview", folder)
            # The signed catalogue is authoritative; public GitHub release state
            # may only remove entries, never authorize an unsigned one.
            cached = {entry["id"] for entry in data["entries"] if previous.get(entry["id"]) == entry}
            write_json(folder/"published.json", sorted(cached))
            destination = self.base/"catalogue"
            publish_directory(folder, destination)
            # Commit the revision only after the signed bundle can be read offline.
            self.verify("catalogue", destination)
            visible = cached.copy()
            try:
                published = self.network.published()
                for entry in data["entries"]:
                    if entry["protocol"] != 1:
                        continue
                    try:
                        self.network.release(entry, published)
                    except (ValueError, KeyError, urllib.error.HTTPError) as error:
                        if isinstance(error, urllib.error.HTTPError) and error.code not in (404, 410):
                            raise
                        visible.discard(entry["id"])
                    else:
                        visible.add(entry["id"])
            finally:
                if visible != cached:
                    write_json(destination/"published.json", sorted(visible))
            return self.catalogue()

    def catalogue_path(self):
        folder = self.base/"catalogue"
        # A power loss between the two publish_directory renames leaves the prior bundle here.
        return folder if folder.exists() else folder.with_name("catalogue.previous")

    def catalogue(self):
        folder = self.catalogue_path()
        data = self.verify("catalogue", folder)
        visible = set(read_json(folder/"published.json"))
        # Only releases confirmed published during the most recent authenticated refresh.
        data["entries"] = [entry for entry in data["entries"] if entry["id"] in visible]
        return data

    def browse(self):
        try:
            return self.refresh()
        except (urllib.error.URLError, TimeoutError, ConnectionError):
            with self.locked():
                return self.catalogue()

    def entry(self, selected, action):
        verified_id(selected)
        for entry in self.catalogue()["entries"]:
            if entry["id"] == selected and entry["action"] == action:
                require(action in ("update", "rollback"), "No authorized update action")
                return entry
        raise ValueError("Release is not currently authorized")

    @staticmethod
    def requires_recovery(pending):
        # Match the initramfs guard for a potentially partial KERNEL/SYSTEM write.
        return (pending/"installing.json").is_file() and (pending/"status").is_file()

    def status(self):
        current = self.current()
        result = {"current": current, "ready": None, "pending": None,
                  "saved_profile": self.saved_profile(current)}
        try:
            result["pending"] = {"state": "request", **read_json(self.base/"intent.json")}
        except FileNotFoundError:
            pass
        if self.restarting():
            result["restarting"] = True
        ready = self.base/"ready"
        if (ready/"request.json").is_file():
            result["ready"] = read_json(ready/"request.json")
        pending = self.base/"pending"
        if pending.is_dir():
            for name in ("request", "installing", "installed", "rejected"):
                if (pending/(name+".json")).is_file():
                    result["pending"] = {"state": name, **read_json(pending/(name+".json"))}
                    break
            if (pending/"status").is_file():
                result["pending"] = result["pending"] or {}
                result["pending"]["detail"] = (pending/"status").read_text()[:200]
        if (self.base/"profile-restore").is_dir():
            result["pending"] = {"state": "profile-restore", "id": current["id"]}
        if self.requires_recovery(pending):
            result["recovery_required"] = True
        if (self.base/"last-healthy.json").is_file():
            result["last_healthy"] = read_json(self.base/"last-healthy.json")
        return result

    def restart(self):
        with self.locked():
            self.require_idle_transaction()
            marker = self.base/"restart-boot-id"
            marker.write_text(self.boot_id())
            try:
                self.service("--no-block", "reboot")
            except BaseException:
                marker.unlink(missing_ok=True)
                raise
        return {"restarting": True}

    def profile_entries(self):
        """Use the same walk for preflight and backup, without entering Docker storage."""
        require(self.userdata.is_dir(), "Kodi profile directory is missing")
        docker = self.userdata/DOCKER_DATA
        links = set()

        def cursor_file(path):
            # Xcursor aliases must stay in the same theme directory. Back up
            # regular copies so older builds can restore the link-free tar.
            relative = path.relative_to(self.userdata)
            error = f"Profile backup contains unsupported file type: {relative}"
            require(len(relative.parts) == 6 and
                    relative.match("addon_data/flatpak.?*/cursors/*/cursors/*"), error)
            seen = set()
            while path not in seen:
                seen.add(path)
                target = Path(os.readlink(path))
                require(len(target.parts) == 1 and target.name not in ("", ".."), error)
                path = path.with_name(target.name)
                try:
                    info = path.lstat()
                except FileNotFoundError as exc:
                    raise ValueError(error) from exc
                if not stat.S_ISLNK(info.st_mode):
                    require(stat.S_ISREG(info.st_mode) and info.st_nlink == 1, error)
                    return path, info.st_size
            raise ValueError(error)

        def walk(path):
            info = path.lstat()
            directory = stat.S_ISDIR(info.st_mode)
            if directory and path == docker:
                return
            if stat.S_ISLNK(info.st_mode):
                source, size = cursor_file(path)
                yield path, source, size
                return
            require(directory or stat.S_ISREG(info.st_mode),
                    f"Profile backup contains unsupported file type: {path.relative_to(self.userdata)}")
            if not directory and info.st_nlink > 1:
                # A second name for the same inode would become a tar hard link.
                key = info.st_dev, info.st_ino
                require(key not in links, "Profile backup contains a hard link")
                links.add(key)
            yield path, path, 0 if directory else info.st_size
            if directory:
                for child in sorted(path.iterdir()):
                    if child.name != "Thumbnails":
                        yield from walk(child)

        yield from walk(self.userdata)

    def backup_size(self):
        # Account for the tar header and block padding for every profile entry.
        return sum(1024 + size for _, _, size in self.profile_entries()) + 10240

    def require_space(self, size):
        require(shutil.disk_usage(self.base).free >= size + RESERVE,
                "Insufficient space for update and profile backup/restore")

    def free_space(self, manifest):
        self.require_space(sum(manifest[key]["bytes"] for key in ("archive", "kernel", "system"))
                           + self.backup_size())

    def download(self, selected, action):
        with self.locked(), tempfile.TemporaryDirectory(dir=self.base) as tmp:
            self.require_idle_transaction()
            entry = self.entry(selected, action)
            folder = Path(tmp)/"ready"
            folder.mkdir()
            catalogue = self.catalogue_path()
            for name in METADATA:
                shutil.copyfile(catalogue/name, folder/name)
            cache = self.base/"cache"/verified_id(selected)
            cached = cache/"archive.tar"
            manifest = None
            if cached.is_file() and (cache/"manifest.json").is_file() and (cache/"manifest.json.minisig").is_file():
                try:
                    for name in ("manifest.json", "manifest.json.minisig"):
                        shutil.copyfile(cache/name, folder/name)
                    candidate = self.verify("release", folder, selected, action)
                    if describe(cached) == {k: candidate["archive"][k] for k in ("bytes", "sha256")}:
                        manifest = candidate
                except (OSError, ValueError):
                    pass
            if manifest is None:
                for name in ("manifest.json", "manifest.json.minisig"):
                    (folder/name).unlink(missing_ok=True)
                self.network.asset(entry["manifest_asset_id"], folder/"manifest.json", LIMIT)
                self.network.asset(entry["manifest_sig_asset_id"], folder/"manifest.json.minisig", 4096)
                manifest = self.verify("release", folder, selected, action)
                assets = self.network.release(entry)
                require(manifest["archive"]["asset_id"] in assets, "Published release is missing its authorized archive")
                cached = None
            if action == "rollback" and self.current()["data_epoch"] != manifest["data_epoch"]:
                self.check_docker_restore()
            self.free_space(manifest)
            part = folder/"archive.tar.part"
            if cached is not None:
                shutil.copyfile(cached, part)
                with part.open("rb") as stream:
                    os.fsync(stream.fileno())
            else:
                last = [-1]
                def progress(done, total):
                    percent = min(100, done * 100 // total)
                    if percent != last[0]:
                        last[0] = percent
                        output({"progress": percent, "bytes": done, "total": total})
                count = manifest["archive"]["bytes"]
                self.network.asset(manifest["archive"]["asset_id"], part, count, count, progress)
            os.replace(part, folder/"archive.tar")
            output({"stage": "Verifying"})
            self.verify("archive", folder, selected, action)
            (folder/"native").mkdir()
            components(folder/"archive.tar", manifest["archive"]["name"], folder/"native", manifest)
            write_json(folder/"request.json", {"id": selected, "action": action})
            self.verify("boot", folder)
            publish_directory(folder, self.base/"ready")
            return {"ready": selected, "action": action, "manifest": manifest}

    def backup(self, current):
        selected = verified_id(current["id"])
        folder = self.base/"backups"
        with tempfile.TemporaryDirectory(dir=folder) as temp:
            snapshot = Path(temp)/"snapshot"
            snapshot.mkdir()
            archive = snapshot/"userdata.tar"
            def profile_filter(member):
                # Recheck the archive type if a file changed since lstat.
                require(member.isfile() or member.isdir(), "Profile backup contains unsupported file type")
                return member
            with tarfile.open(archive, "w") as tar:
                for path, source, _ in self.profile_entries():
                    name = Path("userdata")/path.relative_to(self.userdata)
                    tar.add(source, arcname=str(name), recursive=False, filter=profile_filter)
            with archive.open("rb") as stream:
                os.fsync(stream.fileno())
            receipt = {"id": selected, "data_epoch": current["data_epoch"], **describe(archive)}
            write_json(snapshot/"backup.json", receipt)
            self.preserve_backup(current, receipt["sha256"])
            publish_directory(snapshot, folder/selected)

    def preserve_backup(self, current, replacement_digest):
        previous = self.restore_archive(current).parent
        if not (previous/"backup.json").is_file() or not (previous/"userdata.tar").is_file():
            return
        saved = describe(previous/"userdata.tar")["sha256"]
        if saved == replacement_digest:
            return
        history = previous.parent/"history"/verified_id(current["id"])
        history.mkdir(mode=0o700, parents=True, exist_ok=True)
        destination = history/saved
        if not destination.exists():
            # The archive is immutable. A hard link keeps the earlier snapshot
            # durable without requiring another copy of the media databases.
            with tempfile.TemporaryDirectory(dir=history) as temp:
                staged = Path(temp)/"snapshot"
                staged.mkdir()
                os.link(previous/"userdata.tar", staged/"userdata.tar")
                os.link(previous/"backup.json", staged/"backup.json")
                sync_dir(staged)
                publish_directory(staged, destination)
            sync_dir(history.parent)
            sync_dir(history.parent.parent)

    def matching_backup(self, manifest):
        folder = self.base/"backups"/verified_id(manifest["id"])
        if not (folder/"backup.json").is_file():
            return False
        metadata = read_json(folder/"backup.json")
        return (metadata["id"] == manifest["id"] and metadata["data_epoch"] == manifest["data_epoch"]
                and describe(folder/"userdata.tar") == {k: metadata[k] for k in ("bytes", "sha256")})

    def saved_profile(self, identity):
        archive = self.restore_archive(identity)
        receipt = archive.parent/"backup.json"
        try:
            metadata = read_json(receipt)
            digest = metadata["sha256"]
            if (metadata["id"] == identity["id"] and metadata["data_epoch"] == identity["data_epoch"]
                    and isinstance(digest, str) and len(digest) == 64
                    and all(c in "0123456789abcdef" for c in digest)
                    and archive.stat().st_size == metadata["bytes"]):
                return {"sha256": digest, "saved_at": int(receipt.stat().st_mtime)}
        except (OSError, ValueError, KeyError, TypeError):
            pass
        return None

    def recover_profile(self, digest):
        with self.locked():
            self.require_idle_transaction()
            manual_update = self.base.parent/".update"
            require(not manual_update.is_dir() or not any(manual_update.iterdir()),
                    "A manual update is already staged")
            current = self.current()
            profile = self.saved_profile(current)
            require(profile and digest == profile["sha256"], "Saved settings changed or are unavailable")
            self.restore_layout()
            self.require_space(self.backup_size() + self.restore_space(current))
            intent = self.base/"intent.json"
            write_json(intent, {"id": current["id"], "data_epoch": current["data_epoch"],
                                "profile_digest": digest})
            try:
                self.service("--no-block", "start", "cb1-update-install.service")
            except BaseException:
                intent.unlink(missing_ok=True)
                sync_dir(self.base)
                raise
            return {"scheduled_profile": current["id"]}

    def install_saved_profile(self, intent):
        current = self.current()
        profile = self.saved_profile(current)
        require(current["id"] == intent["id"] and current["data_epoch"] == intent["data_epoch"]
                and profile and profile["sha256"] == intent["profile_digest"],
                "Saved settings changed or are unavailable")
        require(not (self.base/"pending").exists() and not (self.base/"profile-restore").exists(),
                "Previous update or profile restore has not finished")
        self.service("stop", "kodi.service")
        try:
            self.restore_layout()
            self.require_space(self.backup_size() + self.restore_space(current))
            with tempfile.TemporaryDirectory(dir=self.base) as temp:
                staged = Path(temp)/"profile-restore"
                staged.mkdir()
                self.prepare_restore(current, staged/"restore-data")
                self.check_docker_restore()
                write_json(staged/"restore.json", {
                    "id": current["id"], "data_epoch": current["data_epoch"],
                    "previous": f"userdata-before-restore-{time.time_ns()}"})
                publish_directory(staged, self.base/"profile-restore")
            self.finish_saved_profile()
        finally:
            if not (self.base/"profile-restore").exists():
                self.service("--no-block", "start", "kodi.service")

    def finish_saved_profile(self):
        pending = self.base/"profile-restore"
        if not pending.is_dir():
            return
        stored = read_json(pending/"restore.json")
        current = self.current()
        require(stored["id"] == current["id"] and stored["data_epoch"] == current["data_epoch"],
                "Saved settings do not match the running build")
        if not (pending/"backed-up.json").is_file():
            self.backup(current)
            write_json(pending/"backed-up.json", {"id": current["id"]})
        try:
            self.restore(stored, pending/"restore-data")
        except DockerProfileConflict:
            # Docker appeared after staging, before the first rename. Leave
            # the running profile active and do not retry on every boot.
            os.replace(pending, self.base/"failed"/str(time.time_ns()))
            sync_dir(self.base)
            raise
        publish_directory(pending, self.base/"last-profile-restore")

    def restore_archive(self, identity):
        return self.base/"backups"/verified_id(identity["id"])/"userdata.tar"

    def check_docker_restore(self):
        # Older target builds swap all of userdata at boot. An excluded data
        # root would end up in the previous profile, invisible to dockerd.
        if os.path.lexists(self.userdata/DOCKER_DATA):
            raise DockerProfileConflict("Cannot replace Kodi settings while Docker data is stored in the profile")

    def restore_layout(self):
        self.check_docker_restore()
        require(self.userdata.is_dir() and not self.userdata.is_symlink(),
                "Rollback requires a normal local profile directory")
        require(self.userdata.stat().st_dev == self.userdata.parent.stat().st_dev == self.base.stat().st_dev,
                "Rollback requires the profile and update store on the same filesystem")
        # A bind mount can share st_dev with its parent but cannot be renamed.
        path = str(self.userdata.resolve())
        for line in Path("/proc/self/mountinfo").read_text().splitlines():
            mount = line.split()[4]
            for encoded, decoded in ((r"\040", " "), (r"\011", "\t"), (r"\012", "\n"), (r"\134", "\\")):
                mount = mount.replace(encoded, decoded)
            require(mount != path, "Rollback cannot replace a mounted profile directory")

    def restore_space(self, identity):
        # Own backups are uncompressed tar archives. Include filesystem blocks
        # for small files as well as payload size before starting installation.
        with tarfile.open(self.restore_archive(identity), "r:") as tar:
            fs = os.statvfs(self.base)
            block = fs.f_frsize or fs.f_bsize
            return sum(block + ((member.size + block - 1)//block)*block for member in tar)

    def confirm(self, selected, action):
        with self.locked():
            self.require_idle_transaction()
            self.entry(selected, action)
            ready = self.base/"ready"
            require(read_json(ready/"request.json") == {"id": selected, "action": action},
                    "Selected release differs from the verified download")
            manifest = self.verify("boot", ready)
            restore = action == "rollback" and manifest["data_epoch"] != self.current()["data_epoch"]
            require(not restore or self.matching_backup(manifest), "Rollback requires a matching profile backup")
            if restore:
                self.restore_layout()
            self.require_space(self.backup_size() + (self.restore_space(manifest) if restore else 0))
            write_json(self.base/"intent.json", {"id": selected, "action": action, "restore": restore})
            try:
                self.service("--no-block", "start", "cb1-update-install.service")
            except BaseException:
                (self.base/"intent.json").unlink(missing_ok=True)
                raise
            return {"scheduled": selected}

    def install(self):
        with self.locked(blocking=True):
            intent = read_json(self.base/"intent.json")
            # Consume once so a failed/restarted service cannot reboot later.
            (self.base/"intent.json").unlink()
            sync_dir(self.base)
            if "profile_digest" in intent:
                self.install_saved_profile(intent)
                return
            self.entry(intent["id"], intent["action"])
            require(not (self.base/"pending").exists(), "Previous update has not been resolved")
            ready = self.base/"ready"
            require(read_json(ready/"request.json") == {k: intent[k] for k in ("id", "action")}, "Update consent mismatch")
            manifest = self.verify("boot", ready)
            current = self.current()
            restore = intent["action"] == "rollback" and current["data_epoch"] != manifest["data_epoch"]
            require(restore == intent["restore"] and (not restore or self.matching_backup(manifest)),
                    "Rollback profile compatibility changed")
            self.service("stop", "kodi.service")
            try:
                if restore:
                    self.restore_layout()
                self.require_space(self.backup_size() + (self.restore_space(manifest) if restore else 0))
                self.backup(current)
                if restore:
                    self.prepare_restore(manifest, ready/"restore-data")
                    write_json(ready/"restore.json", {"id": manifest["id"], "data_epoch": manifest["data_epoch"],
                                                      "previous": f"userdata-before-restore-{time.time_ns()}"})
                write_json(ready/"origin.json", {"id": verified_id(current["id"])})
                self.verify("boot", ready)
                if restore:
                    self.check_docker_restore()
                os.replace(ready, self.base/"pending")
                sync_dir(self.base)
                os.sync()
                self.service("--no-block", "reboot")
            except BaseException:
                # Never leave an install request armed if the reboot could not be scheduled.
                pending = self.base/"pending"
                if (pending/"request.json").is_file():
                    os.replace(pending/"request.json", pending/"rejected.json")
                    sync_dir(pending)
                elif ready.is_dir():
                    # The verified download is reusable; partial preparation is not.
                    shutil.rmtree(ready/"restore-data", ignore_errors=True)
                    (ready/"restore.json").unlink(missing_ok=True)
                self.service("--no-block", "start", "kodi.service")
                raise

    def prepare_restore(self, identity, destination):
        require(self.matching_backup(identity), "Profile restore archive verification failed")
        source = self.restore_archive(identity)
        with tempfile.TemporaryDirectory(dir=destination.parent) as temp:
            folder = Path(temp)
            with tarfile.open(source, "r:") as tar:
                for member in tar:
                    path = PurePosixPath(member.name)
                    require(path.parts and path.parts[0] == "userdata" and not path.is_absolute()
                            and ".." not in path.parts and (member.isfile() or member.isdir()),
                            "Unsafe profile backup member")
                tar.extractall(folder, filter="data")
            require((folder/"userdata").is_dir(), "Profile backup is missing userdata")
            publish_directory(folder/"userdata", destination)
            os.sync()

    def restore(self, identity, prepared):
        name = identity["previous"]
        require(safe_id(name) and name.startswith("userdata-before-restore-"), "Invalid restore receipt")
        previous = self.base/name
        # The replacement has already been extracted and synced before flashing.
        # Only same-filesystem renames are needed after boot.
        if not prepared.exists():
            require(previous.is_dir() and self.userdata.is_dir(), "Prepared profile is missing; recovery required")
            return
        if previous.exists():
            require(not self.userdata.exists(), "Conflicting profile restore state")
        else:
            require(self.userdata.is_dir(), "Original userdata is missing; recovery required")
            self.check_docker_restore()
            os.replace(self.userdata, previous)
            sync_dir(self.userdata.parent)
            sync_dir(self.base)
        try:
            os.replace(prepared, self.userdata)
            sync_dir(self.userdata.parent)
            sync_dir(prepared.parent)
        except BaseException:
            if not self.userdata.exists() and previous.exists():
                os.replace(previous, self.userdata)
                sync_dir(self.userdata.parent)
                sync_dir(self.base)
            raise

    def postboot(self):
        with self.locked(blocking=True):
            try:
                self.finish_saved_profile()
            except DockerProfileConflict as error:
                print(error, file=sys.stderr)
            pending = self.base/"pending"
            if not (pending/"installed.json").is_file():
                # If installation completed without a durable success receipt,
                # do not start Kodi on data requiring an unperformed restore.
                if (pending/"restore.json").is_file() and (pending/"installing.json").is_file():
                    require(read_json(pending/"restore.json")["id"] != self.current()["id"],
                            "Interrupted rollback requires profile recovery")
                return
            installed = read_json(pending/"installed.json")
            require(installed["id"] == self.current()["id"], "Installed build does not match verified transaction")
            if (pending/"restore.json").is_file() and not (pending/"restored.json").is_file():
                identity = read_json(pending/"restore.json")
                require(identity["id"] == self.current()["id"] and identity["data_epoch"] == self.current()["data_epoch"],
                        "Rollback profile identity mismatch")
                self.restore(identity, pending/"restore-data")
                write_json(pending/"restored.json", identity)

    def healthy(self):
        with self.locked(blocking=True):
            pending = self.base/"pending"
            if not (pending/"installed.json").is_file():
                return
            current = self.current()
            require(read_json(pending/"installed.json")["id"] == current["id"], "Boot identity mismatch")
            self.service("is-active", "--quiet", "kodi.service")
            time.sleep(10)
            self.service("is-active", "--quiet", "kodi.service")
            if (pending/"restore.json").exists():
                require((pending/"restored.json").is_file(), "Rollback profile restore not confirmed")
            write_json(pending/"healthy.json", current)
            publish_directory(pending, self.base/"cache"/verified_id(current["id"]))
            write_json(self.base/"last-healthy.json", current)

    def clean(self):
        """Explicit cleanup only; retain current and most recent prior archive and all backups."""
        with self.locked():
            if (self.base/"pending").exists():
                return {"freed_bytes": 0}
            current = verified_id(self.current()["id"])
            cache = self.base/"cache"
            try:
                previous = verified_id(read_json(cache/current/"origin.json")["id"])
            except (OSError, ValueError, KeyError):
                # Legacy installations have no reliable boot order.
                return {"freed_bytes": 0}
            predecessor = cache/previous
            if not (predecessor/"archive.tar").is_file() or not (predecessor/"healthy.json").is_file():
                return {"freed_bytes": 0}
            freed = 0
            for path in cache.iterdir():
                if path.name in (current, previous) or path.is_symlink() or not path.is_dir() or not safe_id(path.name):
                    continue
                if not (path/"healthy.json").is_file() or not (path/"archive.tar").is_file():
                    continue
                try:
                    identity = read_json(path/"healthy.json")
                    if identity["id"] != path.name or type(identity["sequence"]) is not int:
                        continue
                except (OSError, ValueError, KeyError):
                    continue
                freed += (path/"archive.tar").stat().st_size
                shutil.rmtree(path)
            sync_dir(cache)
            return {"freed_bytes": freed}

    def discard(self):
        with self.locked():
            require(not self.restarting() and not (self.base/"intent.json").exists(),
                    "An update or restart is already scheduled")
            pending = self.base/"pending"
            require(not self.requires_recovery(pending), "Use the trusted CB1 recovery image")
            require(pending.is_dir() and not (pending/"request.json").exists()
                    and not (pending/"installed.json").exists(), "No discardable failed update")
            os.replace(pending, self.base/"failed"/str(time.time_ns()))
            sync_dir(self.base)
            return {"discarded": True}


def main():
    parser = argparse.ArgumentParser()
    commands = parser.add_subparsers(dest="command", required=True)
    for name in ("status", "refresh", "catalogue", "install", "postboot", "healthy", "discard", "clean", "restart"):
        commands.add_parser(name)
    for name in ("download", "confirm"):
        command = commands.add_parser(name)
        command.add_argument("id")
        command.add_argument("action", choices=("update", "rollback"))
    commands.add_parser("recover_profile").add_argument("digest")
    args = parser.parse_args()
    def cancelled(*_):
        raise InterruptedError("Update cancelled")
    signal.signal(signal.SIGTERM, cancelled)
    try:
        manager = Manager()
        method = manager.browse if args.command == "catalogue" else getattr(manager, args.command)
        if hasattr(args, "id"):
            result = method(args.id, args.action)
        elif hasattr(args, "digest"):
            result = method(args.digest)
        else:
            result = method()
        if result is not None:
            output(result)
        return 0
    except (OSError, ValueError, KeyError, RuntimeError, subprocess.SubprocessError, tarfile.TarError) as error:
        output({"error": str(error)[:500]})
        return 1


if __name__ == "__main__":
    sys.exit(main())
