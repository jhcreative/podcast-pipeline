"""
test_short02_slug_guard.py — youtube_shorts.py checks each reel's filename slug against its quote, so a reordered
quotes.json can't put one reel's title and description on another. A slug can come from the quote's reel_hook rather
than its text (E18 reel_09: the hook names its subject, the text never does; the fixture below is invented, FIX-01).
"""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "scripts"))
import youtube_shorts as ys  # noqa: E402

TEXT = "Plenty of gardeners believe it comes down to tools and planting dates. It's about paying attention to the soil."
HOOK = "Compost isn't about clever recipes. It's about paying attention to the soil."


def test_slug_from_hook_matches_text_plus_hook():
    assert not ys.slug_matches("compost-isn-about", TEXT)
    assert ys.slug_matches("compost-isn-about", TEXT + " " + HOOK)


def test_neighbour_quote_still_refused():
    text = "My real secret is mulching. A thick mulch is a slow feeding practice."
    hook = "My real secret is mulching. It's like a winter coat."
    assert not ys.slug_matches("compost-isn-about", text + " " + hook)
