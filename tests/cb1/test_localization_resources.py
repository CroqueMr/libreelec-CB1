"""Validate the shipped localization fragments against the canonical Kodi source."""
import hashlib
import json
from pathlib import Path
import re
import unittest
from localization_helpers import catalog
from test_native_video_source import TREE

REPO = Path(__file__).resolve().parents[2]
ROOT = REPO / 'projects/Generic/filesystem/usr/share/kodi/system/cb1'
PANEL = ROOT.parents[1] / 'media/cb1/IncludesDVProcessInfo.xml'


def entries(text):
    for match in re.finditer(r'^msgctxt "#(\d+)"\nmsgid (.+(?:\n".*")*)\nmsgstr (.+(?:\n".*")*)$', text, re.M):
        def decode(value):
            return ''.join(json.loads(line) for line in value.splitlines())
        yield int(match[1]), decode(match[2]), decode(match[3])


def placeholders(text):
    return (re.findall(r'(?<!\{)\{(?:\d+)?(?::[^{}]+)?\}(?!\})', text),
            sorted(re.findall(r'%(?:\d+\$)?(?:[0-9.#+-]*)(?:[sdifuxX]|ll[du])', text)))


class LocalizationTests(unittest.TestCase):
    def test_fragment_integrity(self):
        source = catalog(TREE)
        fragments = sorted((ROOT / 'language').glob('resource.language.*/strings.po'))
        self.assertEqual(len(fragments), 74)
        inventory = {i for i in source if i == 20478 or 36922 <= i <= 36937 or 40810 <= i <= 41999}
        for path in fragments:
            with self.subTest(locale=path.parent.name):
                content = path.read_text(encoding='utf8')
                rows = list(entries(content))
                ids = {i for i, _, _ in rows}
                self.assertEqual(len(rows), len(ids))
                self.assertEqual(len(rows), len(re.findall(r'^msgctxt "#\d+"$', content, re.M)))
                native_fixes = {177, 178} if path.parent.name == "resource.language.my_mm" else set()
                self.assertEqual(ids, inventory | native_fixes)
                for i, original, translated in rows:
                    self.assertEqual(original, source[i], i)
                    self.assertTrue(translated.strip(), i)
                    self.assertNotIn('\ufffd', translated)
                    self.assertNotIn('\x00', translated)
                    self.assertEqual(placeholders(original), placeholders(translated), i)
                    self.assertEqual(original.count('\n'), translated.count('\n'), i)
                    for term in ('Master Reference', 'LLDV Reference', 'Anime4K Fast', 'FSRCNNX', 'FSR 1'):
                        if term in original:
                            self.assertIn(term, translated, (i, term))
                caption = dict((i, translated) for i, _, translated in rows)[41283]
                self.assertIn('Dolby Vision', caption)
                if path.parent.name in ('resource.language.fr_fr', 'resource.language.fr_ca'):
                    self.assertEqual(caption, 'Le téléviseur ne déclare pas de Dolby Vision')

    def test_localized_panel_ids_and_font_provenance(self):
        source = catalog(TREE)
        for id_text in re.findall(r'\$LOCALIZE\[(\d+)\]', PANEL.read_text()):
            self.assertIn(int(id_text), source)
        notice = (ROOT / 'fonts/NOTICE.txt').read_text()
        for face in (ROOT / 'fonts').glob('*.ttf'):
            self.assertIn(hashlib.sha256(face.read_bytes()).hexdigest(), notice)


if __name__ == '__main__':
    unittest.main()
