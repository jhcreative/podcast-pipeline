"""
test_r1_12_scores_and_pq5c.py — R1-12 (John, 2026-10-25, on E18's second run).

  "yes add scores.md"                                                           → test_scores_*
  q02's close, a clause then its repeat ("what we need, we need more"), lost the repeat: the
  stutter cleanup took a repeat across a comma for a restart                    → test_clean_*
  "stop ending sentences with prepositions - everywhere as a policy" (PQ-5c)    → test_pq5c_*
Every transcript and name here is invented (FIX-01).
"""

import json
import sys
import tempfile
import types
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent  # the repo root: tests/ is one level down
sys.path.insert(0, str(REPO))

from rockstar.content import score_sheet  # noqa: E402
from rockstar.gates import quote_gate, quote_title  # noqa: E402

PICK = {
    "id": "q01",
    "heading": "The Garden After the Frost",
    "answers": "Does desire come back | after a long winter?",
    "scores": {"seo": 5, "aeo": 4, "geo": 3, "stop": 5},
    "tape_check": {
        "verdict": "listen",
        "span_s": 61.4,
        "reasons": ["1 join(s): listen that the passages read as said"],
    },
}
ALT = {
    "id": "q06",
    "heading": "Roots Under the Snow",
    "answers": "Why rest?",
    "scores": {"seo": 3, "aeo": 3, "geo": 2, "stop": 4},
}
DATA = {
    "quotes": [PICK],
    "brand_team": {
        "alternates": [ALT],
        "verbatim": {
            "listen": [{"id": "q01", "reasons": ["1 join(s): listen that the passages read as said"]}],
            "long_form_pending": [{"id": "q01", "span_s": 61.4}],
        },
    },
}


# ── scores.md ─────────────────────────────────────────────────────────────────


def test_scores_sheet_has_picks_alternates_and_the_to_do():
    md = score_sheet.render(DATA, "E99")
    assert md.startswith("# E99 quote scores\n")
    assert (
        "| q01 | The Garden After the Frost | 61 s | listen | Does desire come back \\| after a long winter? | 5 | 4 | 3 | 5 |"
        in md
    )
    assert "## Alternates, best first" in md and "| q06 | Roots Under the Snow | Why rest? | 3 | 3 | 2 | 4 |" in md
    assert "- **q01**: listen. 1 join(s): listen that the passages read as said" in md
    assert "- **q01**: long form (61.4 s), approve or drop it." in md


def test_scores_sheet_without_alternates_or_to_do_leaves_those_out():
    md = score_sheet.render({"quotes": [{"id": "q01", "heading": "A Quiet Morning"}]}, "E99")
    assert "Alternates" not in md and "Before posting" not in md
    assert "| q01 | A Quiet Morning |  |  |  |  |  |  |  |" in md  # missing fields are blank, never a crash


def _round_1():
    sys.modules.setdefault("anthropic", type(sys)("anthropic"))
    sys.modules["anthropic"].Anthropic = object
    from rockstar.jobs import round_1

    return round_1


def _fake_drive(round_1, existing):
    """Drive with `existing` root files; records what is archived and uploaded."""
    seen = {"archived": [], "uploaded": []}
    drive = types.SimpleNamespace(
        list_folder=lambda fid: [{"id": f"id-{n}", "name": n, "mimeType": "text/plain"} for n in existing],
        create_folder=lambda name, parent_folder_id: {"id": "archive"},
        move_file=lambda fid, dest: seen["archived"].append(fid.removeprefix("id-")),
        upload_file=lambda path, folder: seen["uploaded"].append(Path(path).name),
    )
    round_1.drive_client = drive
    return seen


def test_scores_round_1_uploads_the_sheet_and_archives_the_old_one():
    round_1 = _round_1()
    real = round_1.drive_client
    tmp = Path(tempfile.mkdtemp(prefix="r1-12-"))
    quotes = tmp / "quotes.json"
    quotes.write_text(json.dumps(DATA), encoding="utf-8")
    try:
        seen = _fake_drive(round_1, ["quotes.json", "scores.md"])
        round_1._upload_artifacts("folder", "E99", quotes, [quotes, tmp / "absent.json"])
        assert sorted(seen["archived"]) == ["quotes.json", "scores.md"], seen
        assert seen["uploaded"] == ["quotes.json", "scores.md"], seen
    finally:
        round_1.drive_client = real


def test_scores_toby1_a_sheet_this_run_cant_write_still_takes_the_old_one_away():
    round_1 = _round_1()
    real = round_1.drive_client
    tmp = Path(tempfile.mkdtemp(prefix="r1-12-"))
    quotes = tmp / "quotes.json"
    quotes.write_text("{not json", encoding="utf-8")  # the sheet can't be rendered from this
    try:
        seen = _fake_drive(round_1, ["quotes.json", "scores.md"])
        round_1._upload_artifacts("folder", "E99", quotes, [quotes])
        assert "scores.md" in seen["archived"] and seen["uploaded"] == ["quotes.json"], seen
    finally:
        round_1.drive_client = real


def test_scores_a_sheet_that_cant_be_written_never_stops_round_1():
    round_1 = _round_1()
    tmp = Path(tempfile.mkdtemp(prefix="r1-12-"))
    bad = tmp / "quotes.json"
    bad.write_text("{not json", encoding="utf-8")
    assert round_1._write_score_sheet(bad, "E99") is None
    good = tmp / "quotes.json"
    good.write_text(json.dumps(DATA), encoding="utf-8")
    out = round_1._write_score_sheet(good, "E99")
    assert out == tmp / "scores.md" and "q01" in out.read_text(encoding="utf-8")


# ── clean_speech: a repeat across a comma ─────────────────────────────────────


def test_clean_a_repeat_that_closes_a_clause_stays():
    for said in (
        "we notice what we hold, we hold less.",
        "you see what you want, you want more.",
        "we keep what we love, we love it.",
        "It happens because we need, we need more.",  # Toby #3: "because" opens a clause the repeat closes
    ):
        assert quote_gate.clean_speech(said) == said, said


def test_clean_a_restart_still_goes():
    assert quote_gate.clean_speech("And I think, I think the garden knows.") == "And I think the garden knows."
    assert quote_gate.clean_speech("I think, I think the garden knows.") == "I think the garden knows."
    assert quote_gate.clean_speech("So we, we planted.") == "So we planted."
    assert quote_gate.clean_speech("Well, I mean, I mean it.") == "Well, I mean it."
    assert quote_gate.clean_speech("I I planted it.") == "I planted it."  # no comma: the old rule, unchanged


def test_clean_toby4_a_restart_after_a_subordinator_now_stays():
    # The tradeoff, on record: after "that", "said", "if" or "when" the code can't tell a restart from speech, so it
    # keeps both sayings. A kept word never breaks ST-10; a cut one could.
    for said in ("I think that we, we should go.", "She said I, I was wrong.", "If you, you rest, it grows."):
        assert quote_gate.clean_speech(said) == said, said


# ── PQ-5c: no title ends on a preposition ─────────────────────────────────────


def test_pq5c_a_heading_ending_on_a_preposition_fails():
    for t in ("What a Body Is Capable Of", "The Season We Live With", "A Garden Worth Waiting For"):
        rule = quote_title.problem(t, "an invented quote about gardens", "E99_q01")
        assert rule and "preposition (PQ-5c)" in rule, (t, rule)


def test_pq5c_a_phrasal_verb_particle_and_a_rebuilt_heading_pass():
    for t in ("What a Rested Garden Can Do", "Turn It Up Again", "Pull Through", "The Garden After the Frost"):
        assert quote_title.problem(t, "an invented quote about gardens", "E99_q01") is None, t


def test_pq5c_ensure_rewrites_a_stranded_heading():
    quotes = [
        {
            "id": "q01",
            "speaker": "Jane Invented",
            "text": "an invented quote about gardens",
            "heading": "What We Plant For",
        }
    ]
    out, report = quote_title.ensure(quotes, "E99", lambda bad: {"q01": "Why We Plant"})
    assert out[0]["heading"] == "Why We Plant" and report["rewritten"], report


def test_pq5c_every_copy_prompt_carries_the_rule():
    for name in (
        "brand_team_marcus.md",
        "brand_team_lisa.md",
        "title.md",
        "cover_titles.md",
        "seo_captions.md",
        "quote_card_captions.md",
        "faq.md",
        "apple_summary.md",
    ):
        assert "PQ-5c" in (REPO / "prompts" / name).read_text(), name


# ── card captions: a post the batch leaves out is asked for alone ─────────────


def test_cards_a_caption_the_batch_dropped_is_asked_for_alone():
    """E18, 2026-10-25: nine quotes, the one batch call came back without q06, and no card set was built."""
    from rockstar.cards import make_captions
    from rockstar.clients import anthropic_client  # noqa: F401 — the package attribute the fake replaces

    calls = []

    def fake(guest, about, title, quotes):
        calls.append([q["id"] for q in quotes])
        ids = [q["id"] for q in quotes if not (len(quotes) > 1 and q["id"] == "q02")]  # the batch drops q02
        return {
            "guest_intro": "Jane Invented teaches gardeners to rest between seasons.",
            "posts": {
                i: {"opening": f"A note on rest, part {i}.", "hashtags": ["#GenXHitsMenopause", "#Rest", "#Gardens"]}
                for i in ids
            },
        }

    tmp = Path(tempfile.mkdtemp(prefix="r1-12-cards-"))
    quotes = [
        {
            "id": f"q0{n}",
            "speaker": "Jane Invented",
            "text": f"The garden rests in winter, and so do I, every year number {n}.",
        }
        for n in (1, 2, 3)
    ]
    (tmp / "quotes.json").write_text(json.dumps({"quotes": quotes}), encoding="utf-8")
    (tmp / "apple_summary.md").write_text(
        "# Show · S1E99 · A Title\n\n## About Jane Invented\n\nJane Invented teaches gardeners.\n"
    )
    real, argv = sys.modules["rockstar.clients"].anthropic_client.compose_card_captions, sys.argv
    sys.modules["rockstar.clients"].anthropic_client.compose_card_captions = fake
    sys.argv = ["make_captions", "--episode", "99", "--dir", str(tmp), "--title", "A Title"]
    try:
        make_captions.main()
    finally:
        sys.modules["rockstar.clients"].anthropic_client.compose_card_captions, sys.argv = real, argv
    assert calls == [["q01", "q02", "q03"], ["q02"]], calls
    assert sorted(f.name for f in (tmp / "cards").iterdir()) == [f"E99_q0{n}_caption.txt" for n in (1, 2, 3)]


if __name__ == "__main__":
    for name, fn in sorted(globals().items()):
        if name.startswith("test_") and callable(fn):
            fn()
            print("  ok ", name)
