"""
test_r1_13_reel_ends_and_captions.py — R1-13 (E18 review, 2026-10-25: Henry, Lisa, Control).

  reel_07 cut 3 s short (a plural mishear on the last word); first words clipped (no lead-in)
                                                       → reels/test_clip_boundaries.js, cases 3, 5, 6, 7
  the reel captions called the show "Rockstar Blends", invented the guest's credentials and added body claims
                                                       → test_seo_*
  the card openings stated the guest's view as our fact, added a swipe and bait   → test_card_*
Every name here is invented (FIX-01).
"""

import sys
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent  # the repo root: tests/ is one level down
sys.path.insert(0, str(REPO))
sys.modules.setdefault("anthropic", type(sys)("anthropic"))
sys.modules["anthropic"].Anthropic = object

from rockstar.jobs import publish_finalize  # noqa: E402

SUMMARY = """# Gen X Hits Menopause · S1E99 · A Quiet Garden

Heather Reilly Hiemstra sits down with Jane Invented to talk about rest.

If you have ever felt tired, this episode is for you.

Conversations include

- **Rest Is Part of the Work** Jane explains why a garden rests.

- **The Winter Pause** Jane walks through the slow season.

Tune in to hear the whole conversation.

About Jane Invented

Jane Invented teaches gardeners to rest between seasons.

She lives by the sea.
"""


def test_seo_the_guest_bio_comes_from_the_reviewed_summary():
    bio = publish_finalize._guest_bio(SUMMARY)
    assert "Jane Invented teaches gardeners to rest between seasons." in bio and "She lives by the sea." in bio, bio
    assert publish_finalize._guest_bio("no headings at all") == ""  # never raises, never invents


def test_seo_phase_2_hands_the_bio_to_the_reel_captions():
    src = (REPO / "rockstar" / "jobs" / "publish_finalize.py").read_text()
    call = src[src.index("    _caption_and_upload_reels(\n") :]
    assert '"guest_bio": _guest_bio(apple_summary_text)' in call[: call.index(")\n")], "the call doesn't pass the bio"


def test_seo_prompt_names_the_show_and_bans_inventions_and_claims():
    p = (REPO / "prompts" / "seo_captions.md").read_text()
    assert "## Gen X Hits Menopause" in p and "never the show's name" in p
    assert "`guest_bio` only" in p and "Never invent a title" in p
    assert "No claims beyond the quote" in p and "Quote her exactly or not at all" in p
    assert "PQ-5b" in p and "PQ-5c" in p and "`#GenXHitsMenopause`), LinkedIn included" in p
    assert "Rockstar Blends Podcast" not in p and "clinically\ngrounded" not in p and "clinical insight" not in p


def test_card_prompt_points_at_her_view_and_bans_swipes_and_bait():
    p = (REPO / "prompts" / "quote_card_captions.md").read_text()
    assert "Point at her view; never state it as our fact" in p
    assert "No contrast she didn't draw, no swipe" in p and "No bait" in p and "No body claims" in p
    # Toby R1-13 #5: the card prompt named the show "Rockstar Blends" too, and allowed its tag instead of the show's
    assert "The show is **Gen X Hits Menopause**" in p and "**Rockstar Blends** — hosted" not in p
    assert "`#GenXHitsMenopause` or `#RockstarBlends`" not in p


def test_seo_and_card_prompts_never_offer_the_company_tag_as_the_show_tag():
    for name in ("seo_captions.md", "quote_card_captions.md"):
        for line in (REPO / "prompts" / name).read_text().splitlines():
            if "#RockstarBlends" in line:
                assert "#GenXHitsMenopause" in line and ("only" in line or "beside" in line), (name, line)


if __name__ == "__main__":
    for name, fn in sorted(globals().items()):
        if name.startswith("test_") and callable(fn):
            fn()
            print("  ok ", name)
