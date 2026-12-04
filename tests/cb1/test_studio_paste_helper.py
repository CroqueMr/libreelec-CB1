"""Test the existing local LibreELEC paste wrapper without a network request."""
import os, pathlib, subprocess, tempfile, unittest
ROOT=pathlib.Path(__file__).resolve().parents[2]
class PasteHelper(unittest.TestCase):
    def test_requires_success_http_status_and_preserves_link(self):
        helper=pathlib.Path(os.environ.get('CB1_PASTE_HELPER',ROOT/'packages/sysutils/busybox/scripts/pastebinit'))
        with tempfile.TemporaryDirectory() as directory:
            curl=pathlib.Path(directory)/'curl'
            curl.write_text('''#!/bin/sh
cat >/dev/null
[ "${STUB_EXIT:-0}" = 0 ] || exit "$STUB_EXIT"
case " $* " in
 *" --max-time "*" --write-out "*) printf 'https://paste.libreelec.tv/example\\n%s' "$STUB_STATUS" ;;
 *) printf 'https://paste.libreelec.tv/example\\n' ;;
esac
''');curl.chmod(0o755)
            env={**os.environ,'PATH':directory+':'+os.environ['PATH']}
            def run(status,exitcode='0'):
                return subprocess.run(['sh',str(helper)],input=b'raw log\n',capture_output=True,env={**env,'STUB_STATUS':status,'STUB_EXIT':exitcode},timeout=3)
            good=run('201');self.assertEqual(good.returncode,0);self.assertEqual(good.stdout,b'https://paste.libreelec.tv/example\n')
            self.assertNotEqual(run('302').returncode,0)
            self.assertNotEqual(run('500').returncode,0)
            self.assertNotEqual(run('200','28').returncode,0)
if __name__=='__main__':unittest.main()
