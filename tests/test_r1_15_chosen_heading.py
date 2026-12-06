"""
test_r1_15_chosen_heading.py — R1-15 (E18 run 3, 2026-10-26). John chose q08's heading over
the title rule (it echoes the quote's last words); Phase 2's title check rewrote it anyway and saved the
rewrite to Drive. A heading a person chose (heading_override.heading == heading) is kept and reported, never rewritten
(PP-11). Every transcript and name here is invented (FIX-01).
"""

import sys
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO))

from rockstar.gates import quote_title  # noqa: E402

TEXT = "and we rest together, because rest is the real reason the garden grows together"
CHOSEN = "The Real Reason the Garden Grows Together"
RULE = "FAIL E99_q08: title restates the quote -- name its substance, don't repeat it"
OVERRIDE = {"heading": CHOSEN, "rule": RULE, "by": "John", "on": "2026-10-26"}


def _quote(**extra):
    return {"id": "q08", "speaker": "Jane Invented", "text": TEXT, "heading": CHOSEN, **extra}


def test_the_chosen_heading_fails_the_rule_on_its_own():
    assert quote_title.problem(CHOSEN, TEXT, "E99_q08"), "the fixture must break a rule, or it proves nothing"


def test_a_chosen_heading_is_kept_and_reported():
    asked = []
    quotes, report = quote_title.ensure(
        [_quote(heading_override=OVERRIDE)],
        "E99",
        lambda bad: asked.append(bad) or {"q08": "A Different Title"},
    )
    assert quotes[0]["heading"] == CHOSEN and report["kept"] == ["q08"] and not asked, (quotes, report, asked)
    assert report["waive"] == {"q08": "restates"}, report
    line = quote_title.summary(report)
    assert "kept as chosen" in line and "title_check" not in line, line


def test_a_heading_changed_since_the_choice_is_checked_again():
    quotes, report = quote_title.ensure(
        [_quote(heading="The Real Reason the Garden Grows Together Again", heading_override=OVERRIDE)],
        "E99",
        lambda bad: {"q08": "Why the Garden Rests"},
    )
    assert report["kept"] == [] and quotes[0]["heading"] == "Why the Garden Rests", (quotes, report)


def test_without_an_override_the_rule_still_rewrites():
    quotes, report = quote_title.ensure([_quote()], "E99", lambda bad: {"q08": "Why the Garden Rests"})
    assert report["rewritten"] == ["q08"] and quotes[0]["heading"] == "Why the Garden Rests", report


def test_toby2_an_override_waives_only_the_rule_it_records():
    other = {**OVERRIDE, "rule": "FAIL E99_q08: title ends on 'with', a preposition (PQ-5c)"}
    _, report = quote_title.ensure([_quote(heading_override=other)], "E99", lambda bad: {"q08": "Why the Garden Rests"})
    assert report["kept"] == [] and report["rewritten"] == ["q08"], report


def test_toby2_the_card_rules_always_hold():
    long = "The Real Reason the Whole Garden Grows Together Every Single Year"  # over the characters ceiling
    assert "characters" in quote_title.problem(long, TEXT + " every single year", "E99_q08")
    q = _quote(text=TEXT + " every single year", heading=long, heading_override={**OVERRIDE, "heading": long})
    _, report = quote_title.ensure([q], "E99", lambda bad: {"q08": "Why the Garden Rests"})
    assert report["kept"] == [], report
    q2 = _quote(heading=long, heading_override={**OVERRIDE, "heading": long, "rule": "FAIL x: title is 66 characters"})
    _, report2 = quote_title.ensure([q2], "E99", lambda bad: {"q08": "Why the Garden Rests"})
    assert report2["kept"] == [], report2  # a physical rule is never waivable, even when it's the one recorded


def test_toby4_a_curly_apostrophe_still_matches():
    text = "you rest because it's the real reason she’s planting in spring"
    chosen = "The Real Reason She’s Planting in Spring"
    rule = quote_title.problem(chosen, text, "E99_q08")
    assert rule and "restates" in rule, rule
    q = _quote(text=text, heading=chosen, heading_override={"heading": chosen.replace("’", "'"), "rule": rule})
    _, report = quote_title.ensure([q], "E99", lambda bad: {"q08": "Why the Garden Rests"})
    assert report["kept"] == ["q08"], report


def test_toby3_round_1_never_honours_an_override_the_model_wrote():
    sys.modules.setdefault("anthropic", type(sys)("anthropic"))
    sys.modules["anthropic"].Anthropic = object
    from rockstar.jobs import round_1

    real = (round_1.anthropic_client.rewrite_quote_titles, round_1.run_ledger.record, round_1._prepend_standup)
    round_1.anthropic_client.rewrite_quote_titles = lambda title, quotes, bad: {"q08": "Why the Garden Rests"}
    round_1.run_ledger.record = lambda *a, **k: None
    round_1._prepend_standup = lambda *a: None
    try:
        out = round_1._ensure_titles([_quote(heading_override=OVERRIDE)], "E99")
    finally:
        (round_1.anthropic_client.rewrite_quote_titles, round_1.run_ledger.record, round_1._prepend_standup) = real
    assert out[0]["heading"] == "Why the Garden Rests" and "heading_override" not in out[0], out


def test_the_cover_gate_waives_only_the_named_rule():
    from rockstar.cards import make_cover_titles

    quotes = [{"id": "q08", "text": TEXT}]
    assert make_cover_titles._gate({"q08": CHOSEN}, quotes, 99), "the cover gate must fail it on its own"
    assert make_cover_titles._gate({"q08": CHOSEN}, quotes, 99, waive={"q08": "restates"}) == {}
    assert make_cover_titles._gate({"q08": CHOSEN + " & More"}, quotes, 99, waive={"q08": "restates"})


def test_toby_r2_1_the_card_renderers_read_the_waiver_from_the_sidecar(tmp_path):
    from rockstar.cards import cover_titles

    quotes = [{"id": "q08", "text": TEXT}]
    cover_titles.save(str(tmp_path), 99, {"q08": CHOSEN}, "test", quotes)
    try:
        cover_titles.titles_for(str(tmp_path), 99, quotes)
        raise AssertionError("without the waiver the renderers must stop on it")
    except SystemExit as exc:
        assert "restates" in str(exc)
    cover_titles.save(str(tmp_path), 99, {"q08": CHOSEN}, "test", quotes, waive={"q08": "restates"})
    assert cover_titles.titles_for(str(tmp_path), 99, quotes) == {"q08": CHOSEN}


def test_toby_r2_2_a_waiver_never_hides_a_rule_checked_after_it():
    text = "these herbs help with sleep, the ones she swears by every night"
    bait = "Shocking Sleep Herbs I Swear By"  # bait, first person, and a stranded preposition
    first = quote_title.problem(bait, text, "E99_q01")
    assert "PQ-5c" in first, first
    q = {
        "id": "q01",
        "speaker": "Jane Invented",
        "text": text,
        "heading": bait,
        "heading_override": {"heading": bait, "rule": first},
    }
    _, report = quote_title.ensure([q], "E99", lambda bad: {"q01": "Herbs for a Quiet Night"})
    assert report["kept"] == [] and report["rewritten"] == ["q01"], report


def test_phase_2_saves_nothing_when_a_heading_is_only_kept():
    sys.modules.setdefault("anthropic", type(sys)("anthropic"))
    sys.modules["anthropic"].Anthropic = object
    from rockstar.jobs import publish_finalize as pf

    saved = []
    real = (pf._save_fixed_titles, pf._prepend_standup, pf.run_ledger.record)
    pf._save_fixed_titles = lambda *a: saved.append(a) or ""
    pf._prepend_standup = lambda *a: None
    pf.run_ledger.record = lambda *a, **k: None
    try:
        q = _quote(heading_override=OVERRIDE)
        out = pf._fix_quote_titles([q], {"quotes": [q]}, Path("/nonexistent/q.json"), "fid", "folder", "E99", "T")
    finally:
        pf._save_fixed_titles, pf._prepend_standup, pf.run_ledger.record = real
    assert out[0]["heading"] == CHOSEN and saved == [], saved
