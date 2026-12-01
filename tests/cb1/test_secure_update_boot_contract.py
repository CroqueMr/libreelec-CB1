# SPDX-License-Identifier: MIT
from pathlib import Path
import subprocess
import unittest

ROOT=Path(__file__).resolve().parents[2]

class BootContract(unittest.TestCase):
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
