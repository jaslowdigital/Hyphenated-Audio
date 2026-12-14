"""The in-app explanations and docs/USER-GUIDE.md come from one source and must stay in step."""

import re
from pathlib import Path

from stemforge.helptext import GUIDE_ORDER, SECTIONS, full_guide

ROOT = Path(__file__).resolve().parent.parent


def test_user_guide_is_up_to_date():
    guide = (ROOT / "docs" / "USER-GUIDE.md").read_text(encoding="utf-8")
    assert guide == full_guide(), "regenerate it: python -m stemforge.helptext > docs/USER-GUIDE.md"


def test_every_info_button_has_text_and_is_in_the_guide():
    used = set(re.findall(r'info\("([a-z_]+)"\)', (ROOT / "app.py").read_text(encoding="utf-8")))
    assert used, "no info buttons found in app.py"
    assert used <= set(SECTIONS), used - set(SECTIONS)
    assert set(GUIDE_ORDER) == set(SECTIONS)
    for key, (title, body) in SECTIONS.items():
        assert title and len(body) > 80, key
