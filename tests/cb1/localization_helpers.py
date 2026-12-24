"""Resolve localized controls against the authoritative English Kodi catalog in tests."""
import json
import re
import xml.etree.ElementTree as ET
from functools import lru_cache
from pathlib import Path


@lru_cache(maxsize=1)
def catalog(tree):
    path = Path(tree) / 'addons/resource.language.en_gb/resources/strings.po'
    text = path.read_text(encoding='utf-8-sig')
    entries = re.findall(r'^msgctxt "#(\d+)"\s*\nmsgid (.*?(?:\n"[^\n]*")*)\nmsgstr', text, re.M)
    return {int(i): ''.join(json.loads(part) for part in re.findall(r'"(?:\\.|[^"\\])*"', value))
            for i, value in entries}


def english_panel(path, tree):
    strings = catalog(tree)
    panel = ET.parse(path)
    for element in panel.iter():
        if element.text and element.text.startswith('$LOCALIZE['):
            match = re.fullmatch(r'\$LOCALIZE\[(\d+)\]', element.text)
            if match:
                element.text = strings[int(match[1])]
        if element.tag == 'param' and element.get('name') in ('label', 'title', 'value', 'primaryCaption', 'secondaryCaption'):
            match = re.fullmatch(r'\$LOCALIZE\[(\d+)\]', element.get('value', ''))
            if match:
                element.set('value', strings[int(match[1])])
    return panel


def english_cpp_lookup(tree):
    """Use exactly the shipped msgids when a C++ fixture extracts presentation helpers."""
    strings = catalog(tree)
    cases = ['    case %s: {static const std::string value = %s; return value;}' %
             (i, json.dumps(value, ensure_ascii=False)) for i, value in strings.items()
             if i in (20478, 43849, 43877) or 36922 <= i <= 36937 or 40810 <= i <= 41999]
    return ('#include <string>\nconst std::string& Text(unsigned id) {\n  switch (id) {\n' +
            '\n'.join(cases) + '\n  }\n  static const std::string empty; return empty;\n}\n')


def english_value(value, tree):
    if isinstance(value, str):
        match = re.fullmatch(r'\$LOCALIZE\[(\d+)\]', value)
        return catalog(tree)[int(match[1])] if match else value
    if isinstance(value, dict):
        return {key: english_value(item, tree) for key, item in value.items()}
    if isinstance(value, list):
        return [english_value(item, tree) for item in value]
    return value
