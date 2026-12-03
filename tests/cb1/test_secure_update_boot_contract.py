# SPDX-License-Identifier: MIT
from pathlib import Path
import shlex
import subprocess
import tempfile
import unittest

ROOT=Path(__file__).resolve().parents[2]

class BootContract(unittest.TestCase):
    def test_secure_boot_only_warns_for_files_staged_as_legacy_updates(self):
        source = (ROOT / 'packages/sysutils/busybox/scripts/init').read_text()
        start = source.index('cb1_prepare_secure_update() {')
        end = source.index('\nprepare_sysroot() {', start)
        check_update = source[start:end].replace('@CB1_SECURE_UPDATE@', 'yes')
        for staged, should_warn in (
            (None, False), ('.', False), ('notes.txt', False), ('update.tar', True),
            ('update.img.gz', True), ('update.img', True), ('KERNEL', True), ('SYSTEM', True),
        ):
            with self.subTest(staged=staged), tempfile.TemporaryDirectory() as temp:
                root = Path(temp) / '.update'
                if staged is not None:
                    root.mkdir()
                    if staged != '.':
                        (root / staged).touch()
                harness = (
                    f'CB1_UPDATE_BASE={shlex.quote(temp)}\n'
                    f'UPDATE_ROOT={shlex.quote(str(root))}\n'
                    'UPDATE_KERNEL=KERNEL\nUPDATE_SYSTEM=SYSTEM\n'
                    'UPDATE_DISABLED=no\nLIVE=no\n'
                    'progress() { printf "%s\\n" "$*"; }\n'
                    + check_update + '\ncheck_update\n'
                )
                result = subprocess.run(['sh', '-c', harness], capture_output=True, text=True)
                self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
                self.assertEqual(result.stderr, '')
                self.assertEqual('Only authenticated software update' in result.stdout, should_warn)
                self.assertNotIn('Checking for updates', result.stdout)

    def test_secure_receipt_is_created_when_missing(self):
        source=(ROOT/'packages/sysutils/busybox/scripts/init').read_text()
        fn=source[source.index('update_file() {'):source.index('\nupdate_partition() {')]
        with tempfile.TemporaryDirectory() as temp:
            path=Path(temp)
            (path/'SYSTEM.md5').write_text('verified receipt')
            harness=f"CB1_SECURE_INSTALL=yes\nUPDATE_DIR={shlex.quote(temp)}\ndisk=FILE\n"+'''
mount() { :; }
sync() { :; }
StartProgress() { :; }
StopProgress() { :; }
'''+fn+'\nupdate_file receipt SYSTEM.md5 '+shlex.quote(str(path/'installed.md5'))+'\n'
            result=subprocess.run(['sh','-c',harness],capture_output=True,text=True)
            self.assertEqual(result.returncode,0,result.stderr)
            self.assertTrue((path/'installed.md5').is_file())
            self.assertEqual((path/'installed.md5').read_text(),'verified receipt')

    def test_secure_write_failure_does_not_resume_normal_boot(self):
        source=(ROOT/'packages/sysutils/busybox/scripts/init').read_text()
        fn=source[source.index('cb1_update_write_failed() {'):source.index('\ncheck_update() {')]
        with tempfile.TemporaryDirectory() as temp:
            path=Path(temp)
            (path/'pending').mkdir()
            harness=f"CB1_UPDATE_BASE={shlex.quote(temp)}\n"+'''
sync() { :; }
debug_shell() { exit 77; }
'''+fn+'\ncb1_update_write_failed\necho normal-boot\n'
            result=subprocess.run(['sh','-c',harness],capture_output=True,text=True,timeout=5)
            self.assertEqual(result.returncode,77,result.stdout+result.stderr)
            self.assertNotIn('normal-boot',result.stdout)
            self.assertEqual((path/'pending'/'status').read_text().strip(),'write-failed')

    def test_interrupted_write_triggers_recovery_before_ordinary_boot(self):
        source=(ROOT/'packages/sysutils/busybox/scripts/init').read_text()
        fn=source[source.index('cb1_prepare_secure_update() {'):source.index('\ncb1_update_write_failed() {')]
        with tempfile.TemporaryDirectory() as temp:
            path=Path(temp);pending=path/'pending';pending.mkdir()
            (pending/'installing.json').write_text('{}')
            (pending/'status').write_text('writing\n')
            harness=f"CB1_UPDATE_BASE={shlex.quote(temp)}\nUPDATE_DISABLED=no\nLIVE=no\n"+'''
cb1_update_write_failed() { exit 77; }
'''+fn+'\ncb1_prepare_secure_update\necho normal-boot\n'
            result=subprocess.run(['sh','-c',harness],capture_output=True,text=True)
            self.assertEqual(result.returncode,77,result.stdout+result.stderr)
            self.assertNotIn('normal-boot',result.stdout)

    def test_initramfs_stamp_contains_trust_inputs(self):
        with tempfile.TemporaryDirectory() as temp:
            path=Path(temp)
            config=path/'config';config.mkdir()
            for name in ('cb1-update-root.pub','cb1-update-build.json'):
                (config/name).write_text('test input')
            packages=path/'packages';packages.symlink_to(ROOT/'packages',target_is_directory=True)
            recipe=ROOT/'packages/virtual/initramfs/package.mk'
            script=f'''
ROOT={shlex.quote(temp)}
PROJECT=Generic
TARGET_ARCH=x86_64
DEVICE=Generic
get_pkg_directory() {{ :; }}
. {shlex.quote(str(recipe))}
printf '%s\n' "$PKG_NEED_UNPACK"
'''
            result=subprocess.run(['bash','-c',script],capture_output=True,text=True)
            self.assertEqual(result.returncode,0,result.stderr)
            self.assertIn(str(config/'cb1-update-root.pub'),result.stdout)
            self.assertIn(str(config/'cb1-update-build.json'),result.stdout)

    def test_secure_gate_refusal_never_enters_legacy_installer(self):
        source=(ROOT/'packages/sysutils/busybox/scripts/init').read_text()
        start=source.index('check_update() {')
        end=source.index('\nprepare_sysroot() {',start)
        fn=source[start:end].replace('@CB1_SECURE_UPDATE@','yes')
        harness='''progress() { :; }
cb1_prepare_secure_update() { return 1; }
ls() { echo 'legacy installer entered'; exit 99; }
'''+fn+'\ncheck_update\n'
        result=subprocess.run(['sh','-c',harness],capture_output=True,text=True)
        self.assertEqual(result.returncode,0,result.stderr)
        self.assertNotIn('legacy installer entered',result.stdout)

    def test_guard_checks_target_before_native_writes(self):
        source=(ROOT/'packages/sysutils/busybox/scripts/init').read_text()
        check=source[source.index('check_update() {'):source.index('\nprepare_sysroot() {')]
        self.assertLess(check.index('cb1_prepare_secure_update'),check.index('UPDATE_TAR='))
        self.assertLess(check.index('cb1-update-verify target'),check.index('update_file "Kernel'))
        self.assertIn('CONFIG_CMP=y',(ROOT/'packages/sysutils/busybox/config/busybox-init.conf').read_text())

if __name__=='__main__':unittest.main()
