import json
from pathlib import Path

import pytest

TRANSLATIONS = sorted(
    (Path(__file__).parent.parent / "custom_components/canal_de_isabel_ii/translations").glob("*.json")
)


def strings(node, path=""):
    if isinstance(node, dict):
        for key, value in node.items():
            yield from strings(value, f"{path}.{key}")
    elif isinstance(node, str):
        yield path, node


@pytest.mark.parametrize("file", TRANSLATIONS, ids=lambda file: file.name)
def test_no_angle_brackets(file):
    # The frontend reads the strings as ICU messages, where <...> is a tag:
    # a text like "cost_<contract>" shows "Translation error: UNCLOSED_TAG".
    found = [path for path, text in strings(json.loads(file.read_text())) if "<" in text or ">" in text]
    assert not found
