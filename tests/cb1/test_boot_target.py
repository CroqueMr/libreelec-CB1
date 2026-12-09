import importlib.machinery
import importlib.util
import struct
import subprocess
import tempfile
import time
import unittest
import uuid
from pathlib import Path
from unittest.mock import patch

source = Path(__file__).resolve().parents[2] / 'projects/Generic/filesystem/usr/bin/cb1-boot-target'
loader = importlib.machinery.SourceFileLoader('cb1_boot_target', str(source))
spec = importlib.util.spec_from_loader(loader.name, loader)
boot = importlib.util.module_from_spec(spec)
with patch("sys.dont_write_bytecode", True):
    loader.exec_module(boot)


class BootTargetTest(unittest.TestCase):
    def setUp(self):
        work = tempfile.TemporaryDirectory()
        self.addCleanup(work.cleanup)
        self.root = Path(work.name)
        self.efi, self.partitions, self.update, self.manual = [
            self.root / name for name in ('efivars', 'partuuid', 'cb1-update', 'update')]
        for path in (self.efi, self.partitions, self.manual):
            path.mkdir()
        self.set_var('BootCurrent', struct.pack('<H', 1))
        self.set_var('BootOrder', struct.pack('<HHHH', 1, 2, 3, 4))
        self.part = self.entry(1, 'LibreELEC')
        self.other = self.entry(2, 'Linux on SSD')
        self.entry(3, 'Disabled', active=False)
        self.entry(4, 'Removed', attached=False)
        self.deadline = time.monotonic_ns() // 1_000_000 + 10000
        self.calls = []
        self.fail_reboot = False
        self.reboot_times_out = False
        self.mock = patch.multiple(boot, EFI=self.efi, partitions=self.attached, UPDATE=self.update,
                                   MANUAL=self.manual, run_command=self.command,
                                   boot_id=lambda: 'test-boot')
        self.mock.start()
        self.addCleanup(self.mock.stop)

    def attached(self):
        return {(link.name, 1): [(link.resolve().name, 8)] for link in self.partitions.iterdir()}

    def set_var(self, name, data):
        (self.efi / f'{name}-{boot.GLOBAL}').write_bytes(b'\x07\0\0\0' + data)

    def entry(self, number, name, *, active=True, attached=True):
        guid = uuid.uuid4()
        if attached:
            dev = self.root / f'vda{number}'
            dev.touch()
            (self.partitions / str(guid)).symlink_to(dev)
        hd = struct.pack('<BBHIQQ16sBB', 4, 1, 42, 1, 2048, 100000, guid.bytes_le, 2, 2)
        end = b'\x7f\xff\x04\x00'
        self.set_var(f'Boot{number:04X}', struct.pack('<IH', int(active), len(hd)+len(end)) +
                     (name+'\0').encode('utf-16-le') + hd+end)
        return guid

    def command(self, *args):
        self.calls.append(args)
        if args == (boot.SYSTEMCTL, '--no-block', 'reboot'):
            self.assertEqual(boot.var('BootNext'), struct.pack('<H', 2))
            if self.reboot_times_out:
                raise subprocess.TimeoutExpired(args, 4)
            if self.fail_reboot:
                raise OSError('reboot denied')

    def test_lists_only_attached_alternative_active_entries(self):
        result = boot.targets()
        self.assertEqual(len(result), 1)
        self.assertEqual(result[0]['label'], 'Linux on SSD')
        self.assertEqual(result[0]['partition'], 'vda2')

    def test_choice_is_revalidated_after_disk_removed_or_entry_reused(self):
        token = boot.targets()[0]['target']
        (self.partitions / str(self.other)).unlink()
        with self.assertRaisesRegex(boot.Refusal, 'boot-target-changed'):
            boot.restart(token, self.deadline)
        self.entry(2, 'Linux on SSD')
        with self.assertRaisesRegex(boot.Refusal, 'boot-target-changed'):
            boot.restart(token, self.deadline)
        self.assertEqual(self.calls, [])

    def test_update_and_existing_bootnext_are_respected(self):
        token = boot.targets()[0]['target']
        (self.manual/'update.tar').touch()
        with self.assertRaisesRegex(boot.Refusal, 'system-legacy-update-pending'):
            boot.restart(token, self.deadline)
        (self.manual/'update.tar').unlink()
        self.set_var('BootNext', struct.pack('<H', 4))
        with self.assertRaisesRegex(boot.Refusal, 'boot-next-already-set'):
            boot.restart(token, self.deadline)
        self.assertEqual(self.calls, [])

    def test_rejects_partitions_with_duplicate_signatures(self):
        token = boot.targets()[0]['target']
        with patch.object(boot, 'partitions', return_value={(str(self.other),1): [('vda2',8),('nvme0n1p1',9)]}):
            self.assertEqual(boot.targets(), [])
            with self.assertRaisesRegex(boot.Refusal, 'boot-target-changed'):
                boot.restart(token, self.deadline)
        self.assertEqual(self.calls, [])

    def test_reboot_only_after_setting_and_verifying_bootnext(self):
        before = boot.var('BootOrder')
        boot.restart(boot.targets()[0]['target'], self.deadline)
        self.assertEqual(self.calls, [(boot.SYSTEMCTL, '--no-block', 'reboot')])
        self.assertEqual(boot.var('BootOrder'), before)
        with self.assertRaisesRegex(boot.Refusal, 'system-job-busy'):
            boot.restart(boot.targets()[0]['target'], self.deadline)

    def test_rejects_replaced_disk_even_if_it_reuses_the_name_and_partition_guid(self):
        token = boot.targets()[0]['target']
        with patch.object(boot, 'partitions', return_value={(str(self.other),1): [('vda2',9)]}):
            with self.assertRaisesRegex(boot.Refusal, 'boot-target-changed'):
                boot.restart(token, self.deadline)
        self.assertEqual(self.calls, [])

    def test_expired_confirmation_cannot_reboot(self):
        token = boot.targets()[0]['target']
        with self.assertRaisesRegex(boot.Refusal, 'boot-restart-failed'):
            boot.restart(token, 0)
        with patch.object(boot.time, 'monotonic_ns', side_effect=(0, 1000000)):
            with self.assertRaisesRegex(boot.Refusal, 'boot-restart-failed'):
                boot.restart(token, 1)
        self.assertIsNone(boot.var('BootNext'))
        self.assertFalse((self.update/'restart-boot-id').exists())
        self.assertEqual(self.calls, [])

    def test_ambiguous_request_keeps_bootnext_armed(self):
        self.reboot_times_out = True
        with self.assertRaisesRegex(boot.Refusal, 'boot-result-unknown'):
            boot.restart(boot.targets()[0]['target'], self.deadline)
        self.assertEqual(boot.var('BootNext'), struct.pack('<H', 2))
        self.assertTrue((self.update/'restart-boot-id').exists())

    def test_failed_reboot_clears_our_bootnext_and_marker(self):
        self.fail_reboot = True
        with self.assertRaisesRegex(boot.Refusal, 'boot-restart-failed'):
            boot.restart(boot.targets()[0]['target'], self.deadline)
        self.assertIsNone(boot.var('BootNext'))
        self.assertFalse((self.update/'restart-boot-id').exists())
        self.assertEqual(self.calls[-1], (boot.SYSTEMCTL, '--no-block', 'reboot'))


if __name__ == '__main__':
    unittest.main()
