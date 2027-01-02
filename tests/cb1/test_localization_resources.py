"""Validate the shipped localization fragments against the canonical Kodi source."""
import hashlib
import json
from pathlib import Path
import re
import subprocess
import unittest
import xml.etree.ElementTree as ET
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
    def test_player_info_condition_labels_are_safe_after_localization(self):
        # Kodi expands $LOCALIZE before it tokenizes boolean expressions.
        panel = ET.parse(PANEL)
        conditions = [e.text for e in panel.iter('expression')]
        conditions.extend(e.get('condition') for e in panel.findall('.//*[@condition]'))
        conditions.extend(e.get('value', '') for e in panel.findall('.//param[@name="visible"]'))
        ids = {int(i) for i in re.findall(r'\$LOCALIZE\[(\d+)\]', ' '.join(conditions))}
        operators = re.compile(r'[+|!\[\]]')
        source = catalog(TREE)
        for i in ids:
            self.assertNotRegex(source[i], operators, str(i))
        for path in (ROOT / 'language').glob('resource.language.*/strings.po'):
            with self.subTest(locale=path.parent.name):
                for i, _, text in entries(path.read_text(encoding='utf8')):
                    if i in ids:
                        self.assertNotRegex(text, operators, str(i))

    def test_fragment_integrity(self):
        source = catalog(TREE)
        self.assertEqual(source[41761], "Useful bits")
        self.assertEqual(source[41766], "Dolby Vision P20 · Unsupported format")
        model_names = {41370}  # ArtCNN C4F16 has the same spelling in every locale.
        self.assertEqual(source[41370], "ArtCNN C4F16")
        fragments = sorted((ROOT / 'language').glob('resource.language.*/strings.po'))
        self.assertEqual(len(fragments), 74)
        inventory = {i for i in source if i == 20478 or 36922 <= i <= 36937 or (40810 <= i <= 41999 and i != 41229) or i == 42656 or 44844 <= i <= 44864}
        for path in fragments:
            with self.subTest(locale=path.parent.name):
                content = path.read_text(encoding='utf8')
                rows = list(entries(content))
                ids = {i for i, _, _ in rows}
                self.assertEqual(len(rows), len(ids))
                self.assertEqual(len(rows), len(re.findall(r'^msgctxt "#\d+"$', content, re.M)))
                native_fixes = {177, 178} if path.parent.name == "resource.language.my_mm" else set()
                beta_logging = {41229} if path.parent.name in {
                    "resource.language.fr_fr", "resource.language.hu_hu"
                } else set()
                folder_upscaling = set(range(41312, 41318))
                policy_labels = set(range(41346, 41358))
                localized_folder = folder_upscaling if path.parent.name in {
                    "resource.language.fr_fr", "resource.language.hu_hu"
                } else set()
                new_folder_labels = {41313, 41317}
                languages = {f'resource.language.{lang}' for lang in
                             ('fr_fr', 'fr_ca', 'hu_hu', 'de_de', 'es_es', 'es_ar', 'es_mx',
                              'it_it', 'pt_br', 'pt_pt', 'pl_pl')}
                localized_policy = policy_labels | new_folder_labels if path.parent.name in languages else set()
                hungarian_v2 = {42815, 42880, 42926} if (
                    path.parent.name == "resource.language.hu_hu"
                ) else set()
                playback_sections = {42706, 42707, 42708, 42714, 42715, 42716, 42729, 42730,
                                     42752, 42753, 43800, 43801} if path.parent.name in languages | {
                    'resource.language.ja_jp', 'resource.language.ko_kr',
                    'resource.language.nl_nl', 'resource.language.ru_ru',
                    'resource.language.tr_tr', 'resource.language.zh_cn', 'resource.language.zh_tw',
                } else set()
                panel_labels = set()
                if playback_sections:
                    panel_labels = {
                        42605, 42608, *range(42626, 42630), 42633, 42634, *range(42637, 42643),
                        42660, 42661, 42662, *range(42666, 42672), 42673, 42705, 42710, 42712,
                        *range(42731, 42751), 42819, 42868, 42914,
                        *range(43840, 43844), *range(43845, 43850), 43853, 43855, 43856,
                        43859, *range(43861, 43866), *range(43870, 43873), *range(44720, 44730),
                        *range(44800, 44843),
                    }
                    if path.parent.name in {'resource.language.pl_pl', 'resource.language.ru_ru'}:
                        panel_labels.add(44843)
                player_info = {43844, 43875, 43876}
                output_labels = {43852, 43857, 43900, 43921}
                display_target = (set(range(43877, 43886)) | set(range(43901, 43921)) | set(range(43922, 43926))
                                  if playback_sections else set())
                shared_profile = {43877, 43880, 43881, 43882, 43883, 43884, 43923}
                self.assertEqual(ids, (inventory - folder_upscaling - policy_labels - model_names) | native_fixes |
                                 beta_logging | localized_folder | localized_policy | hungarian_v2 |
                                 playback_sections | panel_labels | player_info | output_labels |
                                 display_target | shared_profile | (set(range(44374, 44392)) if playback_sections else set()) |
                                 {43926, 43927, 43928, 43929, 43930})
                for i, original, translated in rows:
                    # Kodi falls back to English if the source text differs for the same ID.
                    self.assertEqual(original, source[i], i)
                    self.assertTrue(translated.strip(), i)
                    self.assertNotIn('\ufffd', translated)
                    self.assertNotIn('\x00', translated)
                    self.assertEqual(placeholders(original), placeholders(translated), i)
                    self.assertEqual(original.count('\n'), translated.count('\n'), i)
                    for term in ('Master Reference', 'LLDV Reference', 'Anime4K Fast', 'FSRCNNX', 'FSR 1'):
                        if term in original:
                            self.assertIn(term, translated, (i, term))
                strings = {i: value for i, _, value in rows}
                self.assertEqual(len({strings[i] for i in (43928, 43929, 43930)}), 3)
                self.assertIn("L5", strings[43927])
                self.assertIn("TV-led", strings[43927])
                self.assertNotEqual(strings[41762], strings[41763])
                for label in (41705, 41757, 41758, *range(41760, 41767)):
                    self.assertIn(label, strings)
                self.assertIn("20", strings[41766])
                if playback_sections:
                    self.assertIn(strings[40876], strings[44818])
                    self.assertNotEqual(strings[44837], strings[44838])
                    self.assertEqual(strings[43801], 'CB1 Studio & Remote')
                    self.assertIn(strings[43801], strings[42706])
                    self.assertIn('LG', strings[42707])
                self.assertIn('IPT', strings[40917])
                self.assertIn('5', strings[40917])
                self.assertIn('Dolby Vision Master Reference', strings[43857])
                self.assertIn('Dolby Vision LLDV 4:2:2', strings[43921])
                caption = strings[41283]
                self.assertIn('Dolby Vision', caption)
                if path.parent.name in ('resource.language.fr_fr', 'resource.language.fr_ca'):
                    self.assertEqual(caption, 'Le téléviseur ne déclare pas de Dolby Vision')

    def test_studio_fallback_matches_native_labels(self):
        studio = TREE / 'system/cb1-studio/studio-language.js'
        # Evaluate the final table, including overrides from later Kodi overlays.
        program = studio.read_text(encoding='utf8') + '''
for(const locale of studioLocales){
  if(locale.startsWith('en_'))continue;
  for(const key of ['Active signal','Resolution','Refresh rate','No video playing',
                    'Live Edit unavailable','Output pending','Actual','Programmed',
                    'Gain and dynamics','Master gain','Auto reduction','After clipping',
                    'Stereo downmix','Acoustics','Bass management','Spatialisation',
                    'Virtual room','Link L/R','Per speaker','Custom position','Elevation'])
    if(!studioTranslations[locale]?.[key]?.trim())throw Error(locale+' '+key);
}
process.stdout.write(JSON.stringify([studioNativeEnglish, studioLocales]));
'''
        labels, locales = json.loads(subprocess.check_output(
            ['node', '-'], input=program.encode('utf8')))
        shipped = {p.parent.name.removeprefix('resource.language.')
                   for p in (ROOT / 'language').glob('resource.language.*/strings.po')}
        self.assertCountEqual(locales, shipped | {'en_gb'})
        source = catalog(TREE)
        for key, label in labels.items():
            self.assertEqual(label, source[int(key)], key)
        for key in (43852, 43857, 43900, 43921, *range(43877, 43886), *range(43901, 43921), *range(43922, 43928)):
            self.assertIn(str(key), labels)

    def test_hungarian_playback_terms_in_kodi_and_studio(self):
        path = ROOT / 'language/resource.language.hu_hu/strings.po'
        strings = {i: label for i, _, label in entries(path.read_text(encoding='utf8'))}
        self.assertEqual(strings[40876], 'Lejátszási módok')
        self.assertEqual(strings[41130], 'SDR Konverzió')
        self.assertEqual(strings[40925], 'L2 trimek kikapcsolása')
        self.assertEqual(strings[41344], 'Dolby Vision Player-Led (LLDV)')
        self.assertEqual(strings[41646], 'HDMI formátum')
        self.assertIn('Válaszd', strings[42815])
        self.assertIn('LLDV Reference', strings[42926])
        self.assertIn('válaszd', strings[41304])
        self.assertEqual(strings[41312], 'Mappánkénti felskálázás')

        studio = TREE / 'system/cb1-studio'
        browser = (studio / 'studio.js').read_text(encoding='utf8')
        language = (studio / 'studio-language.js').read_text(encoding='utf8')
        self.assertIn("esc(t('HDMI format'))", browser)
        self.assertIn("studioSignalLabels(video,languageTag,t)", browser)
        self.assertEqual(strings[41519], 'Lejátszási lánc')
        self.assertTrue(strings[41347].startswith('Válassz '))
        self.assertIn("BT.709", strings[41271])
        self.assertIn("'Circuit':'Lejátszási lánc'", language)
        self.assertIn("'Circuit Profiles':'Lejátszási lánc profiljai'", language)
        self.assertIn("'Dolby Vision LLDV':'Dolby Vision Player-Led (LLDV)'", language)

    def test_localized_panel_ids_and_font_provenance(self):
        source = catalog(TREE)
        for id_text in re.findall(r'\$LOCALIZE\[(\d+)\]', PANEL.read_text()):
            self.assertIn(int(id_text), source)
        notice = (ROOT / 'fonts/NOTICE.txt').read_text()
        for face in (ROOT / 'fonts').glob('*.ttf'):
            self.assertIn(hashlib.sha256(face.read_bytes()).hexdigest(), notice)


if __name__ == '__main__':
    unittest.main()
