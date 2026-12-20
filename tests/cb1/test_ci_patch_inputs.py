# SPDX-License-Identifier: MIT
"""Check actual CI patch globs with absent optional input directories."""
from pathlib import Path
import subprocess
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[2]


class CIPatchInputs(unittest.TestCase):
    def test_missing_optional_directory_does_not_become_a_literal_input(self):
        script = (ROOT / '.github/scripts/prepare-test-sources.sh').read_text()
        setup = script.split('pin() {', 1)[0] + 'linux_version=fixture\n'
        cases = [
            ('packages/linux/patches/default/*.patch',
             ['packages/linux/patches/default/base.patch']),
            ('packages/linux/patches/default/*.patch',
             ['packages/linux/patches/default/base.patch',
              'projects/Generic/patches/linux/common.patch',
              'projects/Generic/patches/linux/fixture/guard.patch']),
            ('packages/linux/patches/default/*.patch', []),
        ]
        for first_glob, expected in cases:
            with self.subTest(first_glob=first_glob, expected=expected):
                loop = script.split('for patch_file in ' + first_glob, 1)[1]
                header = first_glob + loop.split('; do', 1)[0]
                probe = setup + 'for patch_file in ' + header + '; do\n'
                probe += 'test -f "$patch_file" || exit 42\nprintf "%s\\n" "$patch_file"\ndone\n'
                with tempfile.TemporaryDirectory() as folder:
                    root = Path(folder)
                    inactive = root / 'projects/Generic/patches/linux/other/ignored.patch'
                    inactive.parent.mkdir(parents=True)
                    inactive.touch()
                    for name in expected:
                        target = root / name
                        target.parent.mkdir(parents=True, exist_ok=True)
                        target.touch()
                    result = subprocess.run(['bash', '-c', probe], cwd=root,
                                            capture_output=True, text=True)
                    self.assertEqual(result.returncode, 0, result.stderr)
                    self.assertEqual(result.stdout.splitlines(), expected)


if __name__ == '__main__':
    unittest.main()
