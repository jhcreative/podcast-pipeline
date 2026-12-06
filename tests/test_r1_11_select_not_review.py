"""
test_r1_11_select_not_review.py — R1-11: the compute goes into choosing quotes, not reviewing them (John, 2026-10-23).

"use compute to make best guesstimate of what is most relevant to [the] audience ... with SEO/AEO/GEO analysis - not in
reviewing or editing direct quotes 5 times. cleanup obvious stutters and such sure, but the whole FDA analysis
everytime may be a bit much - we already have disclaimers ... on the episodes"
  - Round 1's chain is Marcus alone; the full review chain is kept, by name      → test_round1_*
  - Marcus scores candidates (SEO/AEO/GEO/stop) and returns ranked alternates    → test_marcus_*
  - stutters and fillers are cut by the code, never reworded                     → test_clean_*
  - the top-up spends the alternates before it asks Marcus again                 → test_top_up_*
Every transcript and name here is invented (FIX-01). The model is a fake; the code is real.
"""

import json
import os
import sys
import tempfile
import types
from pathlib import Path

import _swap  # noqa: E402 — tests/: fakes go on the package too

REPO = Path(__file__).resolve().parent.parent  # the repo root: tests/ is one level down
sys.path.insert(0, str(REPO))
TMP = Path(tempfile.mkdtemp(prefix="r1-11-"))
os.environ["RUN_LOG_PATH"] = str(TMP / "run_log.jsonl")
if "anthropic" not in sys.modules:
    _a = types.ModuleType("anthropic")
    _a.Anthropic = type("Anthropic", (), {"__init__": lambda self, *a, **k: None})
    _swap.put("anthropic", _a)

from rockstar.clients import anthropic_client  # noqa: E402
from rockstar.gates import quote_gate, quote_tape  # noqa: E402

Q = lambda qid, text, **kw: {"id": qid, "speaker": "Jane Invented", "text": text, "heading": "A Heading", **kw}  # noqa: E731


# ── Round 1: Marcus alone ─────────────────────────────────────────────────────


def test_round1_runs_marcus_alone_and_keeps_the_review_chain_by_name():
    assert anthropic_client._BRAND_TEAM_MEMBERS == ["brand_team_marcus"]
    assert anthropic_client.REVIEW_CHAIN == [
        "brand_team_marcus",
        "brand_team_robert",
        "brand_team_dr_joe",
        "brand_team_lisa",
    ]


def test_round1_chain_is_one_call_and_hands_on_the_alternates():
    reply = {"quotes": [Q(f"q0{i}", f"pick {i}") for i in range(1, 6)], "alternates": [Q("q06", "runner up")]}
    calls = []

    def create(client, **kw):
        calls.append(kw["step"])
        return types.SimpleNamespace(content=[types.SimpleNamespace(text=json.dumps(reply))], stop_reason="end_turn")

    real = (anthropic_client.run_ledger.create, anthropic_client._get_client)
    anthropic_client.run_ledger.create, anthropic_client._get_client = create, lambda: None
    report: dict = {}
    try:
        quotes = anthropic_client.run_brand_team_chain("transcript", {}, report=report)
    finally:
        anthropic_client.run_ledger.create, anthropic_client._get_client = real
    assert calls == ["brand_team.marcus"], calls
    assert [q["id"] for q in quotes] == ["q01", "q02", "q03", "q04", "q05"]
    assert [q["id"] for q in report["alternates"]] == ["q06"], report


def test_marcus_scores_candidates_and_returns_alternates():
    p = (REPO / "prompts" / "brand_team_marcus.md").read_text()
    for need in ("(SEO)", "(AEO)", "(GEO)", '"alternates"', '"scores"', '"answers"', "ten or more candidate"):
        assert need in p, need
    assert "Dr. Joe" not in p and "Lisa" not in p, "no reviewer follows Marcus in Round 1"
    assert "start, stop or dose a medication" in p  # the one claims check that stays his


# ── stutters and fillers: cut by the code ─────────────────────────────────────


def test_clean_cuts_fillers_and_doubled_words():
    c = quote_gate.clean_speech
    assert c("I I think, um, it's, it's the body that knows.") == "I think, it's the body that knows."
    assert c("Um, the the body knows.") == "The body knows."  # the filler's capital goes to the next word
    assert c("It knows. Uh, the body rests.") == "It knows. The body rests."


def test_clean_keeps_emphasis_and_never_rewords():
    c = quote_gate.clean_speech
    assert c("Very very much so. No, no, not like that.") == "Very very much so. No, no, not like that."
    said = "I I think, um, it's, it's the body that knows."
    kept, _ = quote_gate.enforce(
        [Q("q01", c(said))], [{"start": 0, "end": 9, "speaker": "S1", "text": said}], "E99", None
    )
    assert kept[0]["tape_check"]["verdict"] == "verbatim", kept  # a cut: still her words, in order


def test_toby1_a_doubled_negation_is_never_collapsed():
    c = quote_gate.clean_speech
    assert c("I do not not recommend it") == "I do not not recommend it"
    assert c("It is not, not safe") == "It is not, not safe"


def test_toby2_speech_that_repeats_a_word_is_not_a_stutter():
    c = quote_gate.clean_speech
    for said in (
        "When I stopped it, it got worse",
        "If you take it, it helps",
        "The problem is estrogen. Estrogen is not the enemy.",
        "I told her her estrogen was low",
        "What it is is a signal",
        "I think we should. We should wait.",
    ):
        assert c(said) == said, (said, c(said))
    assert c("I think I think we should, in the in the morning") == "I think we should, in the morning"
    for said in (  # Toby's re-review: a word that ends a clause, then a comma, then the next clause
        "Thank you, you were great.",
        "This is for you, you deserve it.",
        "I said to you, you have to ask.",
        "She brought it in, in a box.",
    ):
        assert c(said) == said, (said, c(said))
    assert c("And, and it's, it's the body.") == "And it's the body."  # words that only start a clause still go


def test_toby3_numbers_and_set_phrases_stay():
    c = quote_gate.clean_speech
    for said in ("In twenty twenty, I was diagnosed", "a fifty fifty chance", "Walla Walla", "bye bye", "there there"):
        assert c(said) == said, (said, c(said))


def test_toby4_a_real_word_that_looks_like_a_filler_stays():
    c = quote_gate.clean_speech
    assert c("I ended up in the ER.") == "I ended up in the ER."
    assert c("A 5 mm cyst") == "A 5 mm cyst"


def test_toby5_cleaning_the_tape_leaves_negation_and_join_verdicts_alone():
    for said, quote in (
        ("I do not not recommend it for anyone in my family at all.", "I do not recommend it for anyone in my family"),
        (
            "The first thing I did was, um, walk every single morning before work. Then a long stretch about the "
            "weather, the traffic, the dog, the neighbours and what everyone ate. And it changed how I slept.",
            "The first thing I did was walk every single morning before work. And it changed how I slept.",
        ),
    ):
        raw = [{"start": 0, "end": 30, "speaker": "S1", "text": said}]
        clean = [{"start": 0, "end": 30, "speaker": "S1", "text": quote_gate.clean_speech(said)}]
        v_raw, v_clean = quote_tape.place(quote, raw).verdict, quote_tape.place(quote, clean).verdict
        assert v_raw == v_clean != "verbatim", (quote, v_raw, v_clean)


def test_toby9_a_fillers_sentence_end_moves_to_the_word_before():
    assert quote_gate.clean_speech("It works, um.") == "It works."


def test_the_gate_cleans_before_it_checks():
    tape = [{"start": 0, "end": 9, "speaker": "S1", "text": "So the the body, uh, knows how to rest, it really does."}]
    kept, report = quote_gate.enforce(
        [Q("q01", "So the the body, uh, knows how to rest, it really does.")], tape, "E99", lambda p: []
    )
    assert kept[0]["text"] == "So the body, knows how to rest, it really does.", kept
    assert kept[0]["tape_check"]["verdict"] == "verbatim" and not report["dropped"], report


# ── the top-up spends the alternates first ────────────────────────────────────


def _r1():
    for name in ("rockstar.clients.calendar_client", "rockstar.clients.drive_client", "rockstar.service.db"):
        _swap.put(name, types.ModuleType(name))
    _swap.pop("rockstar.jobs.round_1", None)
    from rockstar.jobs import round_1

    return round_1


def _kept(qid, start):
    return Q(qid, f"quote {qid}", tape_check={"start_ms": start, "end_ms": start + 1000})


def test_top_up_uses_the_alternates_without_asking_marcus_again():
    r1 = _r1()
    have = [_kept(f"q0{i}", i * 5000) for i in range(1, 5)]
    report = {"alternates": [Q("qx", "runner up"), Q("qy", "second runner up")]}

    def chain(**k):
        raise AssertionError("asked Marcus again with alternates in hand")

    def check(quotes, tf, ep, repair, limits):
        assert [q["id"] for q in quotes] == ["q05", "q06"], quotes  # numbered after the highest kept
        return (
            [{**q, "tape_check": {"start_ms": 60000 + i, "end_ms": 60001 + i}} for i, q in enumerate(quotes)],
            {},
            "l",
        )

    tf = TMP / "tf.json"
    tf.write_text(json.dumps({"segments": []}))
    real = (
        r1.anthropic_client.run_brand_team_chain,
        r1.quote_gate.check_selected,
        r1._ensure_titles,
        r1._prepend_standup,
    )
    r1.anthropic_client.run_brand_team_chain = chain
    r1.quote_gate.check_selected = check
    r1._ensure_titles = lambda qs, ep: qs
    r1._prepend_standup = lambda *a: None
    try:
        out = r1._top_up(have, report, "transcript", tf, {}, "E99", None)
    finally:
        (
            r1.anthropic_client.run_brand_team_chain,
            r1.quote_gate.check_selected,
            r1._ensure_titles,
            r1._prepend_standup,
        ) = real
    assert [q["id"] for q in out] == ["q01", "q02", "q03", "q04", "q05"], out
    assert report["top_up"][0]["from"] == "alternates", report


def test_toby7_the_alternates_dont_use_up_a_top_up_and_toby8_guests_go_first():
    r1 = _r1()
    host = "Heather Reilly Hiemstra"
    have = [
        _kept("q01", 0),
        {**_kept("q02", 5000), "speaker": host},
        {**_kept("q03", 9000), "speaker": "John Hiemstra"},
    ]
    report = {"alternates": [Q("qa", "host runner up", speaker="John Hiemstra"), Q("qb", "guest runner up")]}
    asks, seen = [], []

    def chain(transcript_text, episode_metadata, report):
        asks.append(episode_metadata["quotes_needed"])
        return [Q("qn", f"new {len(asks)}")]

    def check(quotes, tf, ep, repair, limits):
        seen.append([q["text"] for q in quotes])
        kept = quotes[:1] if len(seen) == 1 else quotes  # the first alternate in the order given survives
        return (
            [{**q, "tape_check": {"start_ms": 90000 * len(seen), "end_ms": 90000 * len(seen) + 1}} for q in kept],
            {},
            "l",
        )

    tf = TMP / "tf.json"
    tf.write_text(json.dumps({"segments": []}))
    real = (
        r1.anthropic_client.run_brand_team_chain,
        r1.quote_gate.check_selected,
        r1._ensure_titles,
        r1._prepend_standup,
    )
    r1.anthropic_client.run_brand_team_chain = chain
    r1.quote_gate.check_selected = check
    r1._ensure_titles = lambda qs, ep: qs
    r1._prepend_standup = lambda *a: None
    try:
        out = r1._top_up(have, report, "transcript", tf, {}, "E99", None)
    finally:
        (
            r1.anthropic_client.run_brand_team_chain,
            r1.quote_gate.check_selected,
            r1._ensure_titles,
            r1._prepend_standup,
        ) = real
    assert seen[0] == ["guest runner up", "host runner up"], seen  # host-majority set: the guest alternate first
    assert asks == [1], asks  # four after the alternates; one more asked, the alternates didn't use up a try
    assert len(out) == 5, out


def test_toby6_rerun_brand_team_has_a_review_chain_flag():
    src = (REPO / "rockstar" / "tools" / "rerun_brand_team.py").read_text()
    assert '"--review-chain"' in src and "members=anthropic_client.REVIEW_CHAIN if args.review_chain" in src
    assert "if args.review_chain else []" in src  # the reviewer-skip guard only where reviewers run


if __name__ == "__main__":
    for name, fn in sorted(globals().items()):
        if name.startswith("test_") and callable(fn):
            fn()
            print("  ok ", name)
