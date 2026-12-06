"""
test_r1_10_reels_floor.py — R1-10: five quotes, five reels, never delivered short or empty (John, 2026-10-23, E18).

E18 from scratch gave 2 reels from 4 kept quotes and no reel captions:
  - Lisa's restore pass put back "I" and cut "no", so q02 was dropped     → test_restore_*, test_gate_*
  - q04 and q05 were reel_candidate: false, so they had no reel             → test_floor_*, reels/test_reel_selection.js
  - the captions reply had a stray brace; 0 caption files, the job "done"  → test_mend_*, test_captions_*
  - four kept, not topped up to five                                        → test_top_up_*
Every transcript and name here is invented (FIX-01). Models, Drive and the renderer are fakes; the code is real.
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
TMP = Path(tempfile.mkdtemp(prefix="r1-10-"))
os.environ["RUN_LOG_PATH"] = str(TMP / "run_log.jsonl")
if "anthropic" not in sys.modules:
    _a = types.ModuleType("anthropic")
    _a.Anthropic = type("Anthropic", (), {"__init__": lambda self, *a, **k: None})
    _swap.put("anthropic", _a)

from rockstar.clients import anthropic_client  # noqa: E402
from rockstar.gates import quote_gate, quote_tape  # noqa: E402


def seg(start, text, speaker="SPEAKER_01"):
    return {"start": start, "end": start + 10, "text": text, "speaker": speaker}


TAPE = [
    seg(0, "Well, you know, I've never met a single garden that had no way back to its soil."),
    seg(10, "It's a habit of watering. It's a habit, honestly, twenty five summers of watching it."),
    seg(20, "Then a long stretch about scheduling, travel, the weather and what everyone ate for lunch that week."),
    seg(30, "And the soil knows how to rest, it really does."),
]
TP = quote_tape.Tape(TAPE)
Q = lambda qid, text, **kw: {"id": qid, "speaker": "Jane Invented", "text": text, "heading": "A Heading", **kw}  # noqa: E731


def _restore(text):
    return quote_gate.restore(quote_tape.place(text, TP), TP)


# ── the code restores; a model never retypes ──────────────────────────────────


def test_restore_puts_back_a_replaced_word_and_the_cut_negation():
    """E18 q02's shape: 'no' became 'I'. The tape's own words come back, case and punctuation as transcribed."""
    out = _restore("I've never met a single garden that had I way back to its soil. It's a habit of watering.")
    assert out == "I've never met a single garden that had no way back to its soil. It's a habit of watering.", out
    assert quote_tape.place(out, TP).verdict == "verbatim"


def test_restore_keeps_a_filler_cut_and_the_spoken_numbers():
    out = _restore("It's a habit of watering. It's a habit, twenty five summers of watching it.")
    assert out == "It's a habit of watering. It's a habit twenty five summers of watching it.", out
    assert quote_tape.place(out, TP).verdict == "listen"  # the 'no' just before it on the tape: a person listens


def test_restore_marks_a_join_and_drops_a_bridging_word():
    out = _restore("It's a habit of watering. And so the soil knows how to rest, it really does.")
    assert out == "It's a habit of watering. … the soil knows how to rest, it really does.", out
    assert quote_tape.place(out, TP).verdict == "listen"  # a join: a person listens


def test_restore_never_moves_words_a_reorder_goes_to_lisa():
    """In order, only 9 of its 14 words: under RESTORE_MIN_SHARE, so a swap decision (Lisa's), never a restore."""
    assert _restore("the soil knows how to rest, it really does. It's a habit of watering.") is None


def test_restore_refuses_a_quote_not_on_the_tape_or_another_speakers():
    assert _restore("Completely different words that nobody on this tape ever said at all.") is None
    p = quote_tape.place("I've never met a single garden that had no way back", TP, speaker="SPEAKER_00")
    assert p.off_speaker and quote_gate.restore(p, TP) is None


def test_gate_restores_by_code_without_asking_lisa():
    def lisa(problems):
        raise AssertionError(f"Lisa asked about {problems}: the code could restore it")

    kept, report = quote_gate.enforce(
        [Q("q02", "I've never met a single garden that had I way back to its soil.")], TAPE, "E99", lisa
    )
    assert len(kept) == 1 and kept[0]["restored_by"] == "code", kept
    assert "had no way back" in kept[0]["text"]
    assert report["restored_by_code"][0]["id"] == "q02" and not report["dropped"], report


def test_gate_restores_lisas_reply_when_she_puts_words_back_wrong():
    """A quote the code can't restore (not on the tape) goes to Lisa; her swap is restored if it isn't verbatim."""
    swap = Q("q03", "And the soil really knows how to rest, it really does.")
    kept, report = quote_gate.enforce(
        [Q("q03", "Words that were never said on this tape by anybody at all, ever.")], TAPE, "E99", lambda p: [swap]
    )
    assert len(kept) == 1 and kept[0]["text"] == "And the soil knows how to rest, it really does.", kept
    assert not report["dropped"], report


# ── Toby's review (2026-10-23): the cases a restore must refuse or flag ─────


def test_toby1_a_gap_with_another_speakers_word_is_a_join_never_filled():
    tape = [
        seg(0, "I started taking it every night before bed", "SPEAKER_01"),
        seg(5, "Right.", "SPEAKER_00"),
        seg(6, "and my sleep came back within a week", "SPEAKER_01"),
    ]
    tp = quote_tape.Tape(tape)
    out = quote_gate.restore(
        quote_tape.place("I started taking it every night before bed so my sleep came back within a week", tp), tp
    )
    assert "Right" not in (out or ""), out
    assert out == "I started taking it every night before bed … my sleep came back within a week", out


def test_toby2_a_rewrite_is_not_restored_to_a_fragment():
    tape = [seg(0, "Some people say the whole orchestra thing is overplayed, and I agree with them.")]
    tp = quote_tape.Tape(tape)
    p = quote_tape.place(
        "Your hormones are the conductor and when they leave the whole orchestra falls apart in midlife", tp
    )
    assert quote_gate.restore(p, tp) is None  # a swap for Lisa, never "the whole orchestra" as verbatim


def test_toby3_a_restore_that_changes_the_meaning_is_heard_and_named():
    tape = [seg(0, "For me the oil did not help my sleep at all, it was the walking that did.")]
    kept, report = quote_gate.enforce(
        [Q("q01", "For me the oil really helped my sleep at all, it was the walking that did.")],
        tape,
        "E99",
        lambda p: [],
    )
    assert kept and kept[0]["text"].startswith("For me the oil did not help"), (kept, report)
    # restored, then never "verbatim": a person listens, and the standup names it
    assert kept[0]["tape_check"]["verdict"] == "listen", kept
    assert any("restored from the transcript" in r for r in kept[0]["tape_check"]["reasons"])
    assert "restored from the transcript by the code (listen): q01" in quote_gate.standup_line("E99", report)


def test_toby4_a_negation_just_before_the_quote_in_its_sentence_is_put_back():
    """Not verbatim ("I" for "you"): restored from the start of the sentence, which holds the "No"."""
    tape = [seg(0, "No, you cannot just push through it on willpower alone, and nobody should try.")]
    kept, report = quote_gate.enforce(
        [Q("q01", "I cannot just push through it on willpower alone")], tape, "E99", lambda p: []
    )
    assert kept[0]["text"].startswith("No, you cannot"), kept
    assert kept[0]["tape_check"]["verdict"] == "listen"


def test_toby4_a_negation_in_the_sentence_before_stays_out():
    out = _restore("It's a habit of watering. It's a habit, twenty five summers of watching it.")
    assert out.startswith("It's a habit of watering"), out  # "no way back to its soil." ends a sentence first


def test_toby_c1_the_next_sentences_no_is_never_tacked_on():
    tape = [seg(0, "The oil works for my sleep every night. No question about it, honestly.")]
    kept, _ = quote_gate.enforce([Q("q01", "The oil works for my sleep every night.")], tape, "E99", lambda p: [])
    assert kept[0]["text"] == "The oil works for my sleep every night.", kept
    tp = quote_tape.Tape(tape)  # and a restore of it (not verbatim) doesn't tack it on either
    out = quote_gate.restore(quote_tape.place("The oil works for my sleep each night.", tp), tp)
    assert out == "The oil works for my sleep every night.", out


def test_toby_c2_a_listen_quote_is_heard_never_rewritten():
    tape = [seg(0, "My doctor said no to hormones, so I found the oil and it changed everything for me.")]
    kept, report = quote_gate.enforce(
        [Q("q01", "I found the oil and it changed everything for me.")], tape, "E99", lambda p: []
    )
    assert kept[0]["text"] == "I found the oil and it changed everything for me.", kept
    assert kept[0]["tape_check"]["verdict"] == "listen" and not report.get("restored_by_code"), report


def test_a_title_like_dr_is_not_a_sentence_end():
    tape = [seg(0, "I asked Dr. Smith and she said no, you cannot push through it alone and expect it to work.")]
    tp = quote_tape.Tape(tape)
    out = quote_gate.restore(quote_tape.place("I cannot push through it alone and expect it to work.", tp), tp)
    assert not (out or "").startswith("Smith"), out  # never from mid-sentence after "Dr."
    assert quote_gate._ends("It was 2.5 percent") is False and quote_gate._ends("she said so.") is True


def test_toby_c2_a_restore_never_starts_mid_clause():
    tape = [seg(0, "My doctor said no to hormones, so I found the oil and it changed everything for me.")]
    tp = quote_tape.Tape(tape)
    out = quote_gate.restore(quote_tape.place("I found the oil and it changed everything in me.", tp), tp)
    # The whole sentence (her turn starts 7 words back), never "no to hormones, so I found …".
    assert out == "My doctor said no to hormones, so I found the oil and it changed everything for me.", out


# ── a stray closer is mended, never a dropped step ────────────────────────────


def test_mend_removes_stray_closers_and_nothing_else():
    L = anthropic_client._loads_lenient
    assert L('{"quotes": [{"id": "q01", "text": "a."}}}, {"id": "q02"}]}')["quotes"][1] == {"id": "q02"}
    assert L('```json\n{"1": {"instagram": "x"}}, "2": {"instagram": "y"}}\n```') == {
        "1": {"instagram": "x"},
        "2": {"instagram": "y"},
    }
    assert L('{"a": 1}\n\nLet me know if you need anything else.') == {"a": 1}  # prose after: the E27 slice
    for bad in ('{"quotes": [ "cut off', '{"a": 1, "b": } trailing'):
        try:
            L(bad)
        except json.JSONDecodeError:
            continue
        raise AssertionError(f"mended something that isn't a stray closer: {bad!r}")


# ── captions: asked again until every reel has them ───────────────────────────


def _fake_create(replies):
    calls = []

    def create(client, **kw):
        calls.append(kw.get("attempt"))
        text = replies.pop(0)
        return types.SimpleNamespace(content=[types.SimpleNamespace(text=text)], stop_reason="end_turn")

    return create, calls


def _captions_with(replies, n):
    real = (anthropic_client.run_ledger.create, anthropic_client._get_client, anthropic_client._load_prompt)
    create, calls = _fake_create(list(replies))
    anthropic_client.run_ledger.create = create
    anthropic_client._get_client = lambda: None
    anthropic_client._load_prompt = lambda name: "system"
    try:
        out = anthropic_client.compose_seo_captions([Q(f"q0{i}", "x") for i in range(1, n + 1)], "T", "", "", "")
    finally:
        anthropic_client.run_ledger.create, anthropic_client._get_client, anthropic_client._load_prompt = real
    return out, calls


def _cap(k):
    return {"instagram": f"ig {k}", "linkedin": "li", "youtube": "yt"}


def test_captions_mend_the_e18_reply_in_one_try():
    out, calls = _captions_with([json.dumps({"1": _cap(1)})[:-1] + "}}, " + json.dumps({"2": _cap(2)})[1:]], 2)
    assert set(out) == {"1", "2"} and calls == [1], (out, calls)


def test_captions_ask_again_and_keep_what_parsed():
    out, calls = _captions_with(["not json", json.dumps({"1": _cap(1)}), json.dumps({"2": _cap(2)})], 2)
    assert set(out) == {"1", "2"} and calls == [1, 2, 3], (out, calls)


def test_toby7_a_caption_missing_a_platform_is_asked_again():
    part = {"1": {"instagram": "a", "linkedin": "b"}}  # what a mend can leave: youtube lost to the outer object
    out, calls = _captions_with([json.dumps(part), json.dumps({"1": _cap(1)})], 1)
    assert out == {"1": _cap(1)} and calls == [1, 2], (out, calls)


def test_captions_stop_after_three_tries():
    out, calls = _captions_with(["no", "no", "no"], 2)
    assert out == {} and calls == [1, 2, 3], (out, calls)


# ── Phase 2: one reel per quote, captions under each reel's own number ────────


def _pf():
    for name in (
        "rockstar.clients.calendar_client",
        "rockstar.clients.drive_client",
        "rockstar.clients.gmail_client",
        "rockstar.clients.publisher_email",
        "rockstar.service.db",
        "rockstar.content.blog_publish",
        "rockstar.ops.workspace",
    ):
        _swap.put(name, types.ModuleType(name))
    _swap.pop("rockstar.jobs.publish_finalize", None)
    from rockstar.jobs import publish_finalize as pf

    return pf


def _floor_case(quotes, renders_first, renders_again):
    """A fake render: the first (all) run writes `renders_first`; a `--reel NN` run writes NN if it's in
    `renders_again`. Returns (result or exception, alerts, renders asked)."""
    pf = _pf()
    d = Path(tempfile.mkdtemp(dir=TMP))
    reels = d / "reels"
    reels.mkdir()
    qp = d / "quotes.json"
    qp.write_text(json.dumps({"quotes": quotes}))
    for nn in renders_first:
        (reels / f"reel_{nn}_x.mp4").write_bytes(b"x")
    asked, alerts = [], []

    def run_script(cmd, work_dir, label):
        nn = cmd[cmd.index("--reel") + 1]
        asked.append(nn)
        if nn in renders_again:
            (reels / f"reel_{nn}_x.mp4").write_bytes(b"x")
        else:
            raise pf.ScriptFailed("render_reel failed (exit 4)", "")

    real = (pf._run_script, pf._alert)
    pf._run_script, pf._alert = run_script, lambda subject, body: alerts.append((subject, body))
    try:
        try:
            out = pf._reel_floor(["node", "render_reel.js"], reels, qp, d, "E99")
        except pf.PermanentFailure as exc:
            out = exc
    finally:
        pf._run_script, pf._alert = real
    return out, alerts, asked


FIVE = [{"id": f"q0{i}", "index": i} for i in range(1, 6)]


def test_floor_renders_a_missing_reel_again_on_its_own():
    out, alerts, asked = _floor_case(FIVE, ["01", "02", "03", "05"], {"04"})
    assert asked == ["04"] and len(out) == 5 and not alerts, (out, alerts, asked)


def test_floor_delivers_four_and_says_which_is_missing():
    quotes = [*FIVE[:4], {"id": "q05", "index": 5, "reel_skip_reason": "lookup could not find the quote's words"}]
    out, alerts, asked = _floor_case(quotes, ["01", "02", "03", "04"], set())
    assert isinstance(out, list) and len(out) == 4, out
    assert asked == [], asked  # Toby #5: render_reel refuses a lookup skip; asking again is a wasted run
    assert alerts and "reel_05: lookup: lookup could not find" in alerts[0][1], alerts


def test_r1_14_a_correction_lookup_couldnt_place_is_said_with_the_reels():
    quotes = [*FIVE[:4], {"id": "q05", "index": 5, "heard_warnings": ['heard pair "a" -> "b": in the text 0 time(s)']}]
    out, alerts, asked = _floor_case(quotes, ["01", "02", "03", "04", "05"], set())
    assert len(out) == 5 and asked == [], (out, asked)
    assert alerts and "listen to 1 reel end" in alerts[0][0] and "reel_05: heard pair" in alerts[0][1], alerts


def test_toby_c3_nothing_renders_at_all_is_the_workers_to_retry():
    pf = _pf()
    d = Path(tempfile.mkdtemp(dir=TMP))
    (d / "reels").mkdir()
    qp = d / "quotes.json"
    qp.write_text(json.dumps({"quotes": FIVE}))
    boom = pf.ScriptFailed("render_reel failed (exit 1): disk full", "")
    real = pf._run_script
    pf._run_script = lambda *a: (_ for _ in ()).throw(pf.ScriptFailed("again", ""))
    try:
        pf._reel_floor(["node", "render_reel.js"], d / "reels", qp, d, "E99", boom)
    except pf.PermanentFailure as exc:
        raise AssertionError(f"an outage became a PermanentFailure: {exc}") from exc
    except pf.ScriptFailed as exc:
        assert exc is boom
    else:
        raise AssertionError("no reels and nothing raised")
    finally:
        pf._run_script = real


def test_toby_c3_a_top_up_outage_under_the_floor_is_raised_for_the_worker():
    r1 = _r1()
    have = [_kept(f"q0{i}", i * 5000) for i in range(1, 4)]  # three: under the floor

    def chain(**k):
        raise RuntimeError("overloaded (529)")

    real = (r1.anthropic_client.run_brand_team_chain, r1._prepend_standup)
    r1.anthropic_client.run_brand_team_chain, r1._prepend_standup = chain, lambda *a: None
    try:
        r1._top_up(have, {}, "transcript", TMP / "tf.json", {}, "E99", None)
    except RuntimeError as exc:
        assert "529" in str(exc)
    else:
        raise AssertionError("the outage was swallowed under the floor")
    finally:
        r1.anthropic_client.run_brand_team_chain, r1._prepend_standup = real


def test_toby5_a_failed_full_render_falls_through_to_one_reel_at_a_time():
    src = (REPO / "rockstar" / "jobs" / "publish_finalize.py").read_text()
    full = src.index('_run_script(render_cmd, work_dir, "render_reel")')
    catch = src.index("except ScriptFailed as exc:", full)
    assert catch - full < 200 and src.index("_reel_floor(render_cmd", catch) > catch, "the floor runs after a failure"


def test_floor_stops_under_four_before_anything_reaches_drive():
    out, alerts, asked = _floor_case(FIVE, ["01", "03"], {"02"})
    assert isinstance(out, Exception) and "under the floor of 4" in str(out), out
    assert sorted(asked) == ["02", "04", "05"] and "Phase 2 stopped" in alerts[0][0], (asked, alerts)


class _Stop(Exception):
    pass


def _captions_phase2(reel_names, batch, alone):
    pf = _pf()
    d = Path(tempfile.mkdtemp(dir=TMP))
    reels = d / "reels"
    reels.mkdir()
    mp4s = []
    for name in reel_names:
        (reels / name).write_bytes(b"x")
        mp4s.append(reels / name)
    quotes = [Q(f"q0{i}", f"quote {i}", index=i) for i in (1, 3, 4)]
    asked, alerts = [], []

    def compose(quotes, **kw):
        asked.append([q["id"] for q in quotes])
        return batch if len(quotes) > 1 else alone.get(quotes[0]["id"], {})

    real = (pf.anthropic_client.compose_seo_captions, pf._drive_delete_all_by_name, pf._alert)
    pf.anthropic_client.compose_seo_captions = compose
    pf._drive_delete_all_by_name = lambda *a: (_ for _ in ()).throw(_Stop())
    pf._alert = lambda subject, body: alerts.append(subject)
    try:
        pf._caption_and_upload_reels(
            apple_url="",
            blog_post_url="",
            episode_code="E99",
            episode_folder_id="F",
            episode_metadata={},
            episode_title="T",
            folder_files=[],
            only_quotes=None,
            quotes=quotes,
            quotes_with_words=quotes,
            reel_mp4s=mp4s,
            reels_dir=reels,
            reels_only=False,
            spotify_url="",
        )
        out = None
    except (_Stop, pf.PermanentFailure) as exc:
        out = exc
    finally:
        pf.anthropic_client.compose_seo_captions, pf._drive_delete_all_by_name, pf._alert = real
    return out, sorted(p.name for p in reels.glob("*_captions.md")), asked, alerts, reels


def test_captions_land_under_each_reels_own_number():
    """E18: reel_01 and reel_03. Position 2 of the batch is q03's and is written as reel_03_captions.md."""
    out, files, asked, _, reels = _captions_phase2(["reel_01_a.mp4", "reel_03_b.mp4"], {"1": _cap(1), "2": _cap(3)}, {})
    assert isinstance(out, _Stop) and files == ["reel_01_captions.md", "reel_03_captions.md"], (out, files)
    assert asked == [["q01", "q03"]] and "ig 3" in (reels / "reel_03_captions.md").read_text()


def test_a_reel_missing_from_the_batch_is_asked_alone():
    out, files, asked, _, _ = _captions_phase2(
        ["reel_01_a.mp4", "reel_04_c.mp4"], {"1": _cap(1)}, {"q04": {"1": _cap(4)}}
    )
    assert isinstance(out, _Stop) and files == ["reel_01_captions.md", "reel_04_captions.md"], (out, files)
    assert asked == [["q01", "q04"], ["q04"]], asked


def test_a_reel_still_without_captions_stops_phase2_before_upload():
    out, files, _, alerts, _ = _captions_phase2(["reel_01_a.mp4", "reel_04_c.mp4"], {"1": _cap(1)}, {})
    assert not isinstance(out, _Stop) and "no captions for reel(s) 04" in str(out), out
    assert alerts == ["E99: Phase 2 stopped — reels without captions"], alerts


# ── Round 1: topped up to five, stopped under four ────────────────────────────


def _r1():
    for name in ("rockstar.clients.calendar_client", "rockstar.clients.drive_client", "rockstar.service.db"):
        _swap.put(name, types.ModuleType(name))
    _swap.pop("rockstar.jobs.round_1", None)
    from rockstar.jobs import round_1

    return round_1


def _kept(qid, start):
    return Q(qid, f"quote {qid}", tape_check={"start_ms": start, "end_ms": start + 1000})


def test_top_up_asks_for_the_missing_number_and_numbers_after_the_highest():
    r1 = _r1()
    have = [_kept("q01", 0), _kept("q03", 5000), _kept("q04", 9000), _kept("q05", 20000)]
    asked = []

    def chain(transcript_text, episode_metadata, report):
        asked.append((episode_metadata["quotes_needed"], len(episode_metadata["quotes_already_kept"])))
        report["skipped"] = ["brand_team_dr_joe"]  # Toby #6: a top-up's skipped reviewer is never silent
        return [Q("q01", "new one"), Q("q02", "overlaps a kept one")]

    def check(quotes, tf, ep, repair, limits):
        assert [q["id"] for q in quotes] == ["q06", "q07"], quotes  # after the highest kept id, never q01 again
        a = {**quotes[0], "tape_check": {"start_ms": 40000, "end_ms": 41000}}
        b = {**quotes[1], "tape_check": {"start_ms": 5500, "end_ms": 6000}}  # inside q03
        return [a, b], {"dropped": []}, "line"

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
    standup = []
    r1._prepend_standup = lambda ep, line: standup.append(line)
    try:
        out = r1._top_up(have, {}, "transcript", tf, {"guest_name": "Jane Invented"}, "E99", None)
    finally:
        (
            r1.anthropic_client.run_brand_team_chain,
            r1.quote_gate.check_selected,
            r1._ensure_titles,
            r1._prepend_standup,
        ) = real
    assert [q["id"] for q in out] == ["q01", "q03", "q04", "q05", "q06"], out
    assert asked == [(1, 4)], asked  # one needed, four already kept: then five, no second top-up
    assert any("Brand Team top-up 1 for E99: SKIPPED after retry: brand_team_dr_joe" in s for s in standup), standup


def test_a_failed_top_up_leaves_the_decision_to_the_floor():
    r1 = _r1()
    have = [_kept(f"q0{i}", i * 5000) for i in range(1, 5)]
    standup = []

    def chain(**k):
        raise RuntimeError("API down")

    real = (r1.anthropic_client.run_brand_team_chain, r1._prepend_standup)
    r1.anthropic_client.run_brand_team_chain = chain
    r1._prepend_standup = lambda ep, line: standup.append(line)
    try:
        out = r1._top_up(have, {}, "transcript", TMP / "tf.json", {}, "E99", None)
    finally:
        r1.anthropic_client.run_brand_team_chain, r1._prepend_standup = real
    assert out == have and "top-up 1 failed" in standup[0], (out, standup)


if __name__ == "__main__":
    for name, fn in sorted(globals().items()):
        if name.startswith("test_") and callable(fn):
            fn()
            print("  ok ", name)
