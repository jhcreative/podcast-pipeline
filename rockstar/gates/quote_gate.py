"""
quote_gate.py — Round 1's verbatim gate: every quote is what the speaker said, or it's restored, swapped or dropped
(QUOTE-01 B and C; ST-10). CLIP-01c's length check joins the same single pass.

  enforce(quotes, segments, episode_code, repair, limits=None) -> (kept_quotes, report)

Each quote is placed on the transcript with quote_tape (the one tape check). Then:
  not_verbatim  → first the code restores it from the tape (restore(): the transcript's own words, R1-10). Only a
                  quote the code can't restore (not found, another speaker, a reorder) or that is too long goes to
                  Lisa's ONE restore-or-swap pass (`repair`, given each failing id with its reasons). Her replacement
                  is checked again, and restored from the tape if she put words back wrong; still not_verbatim (or
                  left out by her) → dropped, and recorded.
  listen        → kept, and listed for a person (a join, an unruled mishear, mixed speakers, a dropped negation).
  verbatim      → kept.
With `limits` (CLIP-01c, clip_limits.load()), length joins the same single pass: a quote whose segment span is over its
ceiling (standard, or long_form with its written reason) is a problem too. Her cut, swap or long_form mark is checked
again, words and length; still over → dropped and recorded.
Every kept quote carries `tape_check` (verdict, reasons, placement) so a person and the next steps can read it.

Checked by position, never by a model's id (Toby's review): a missing or repeated id is renumbered first (`qNN`, the
first free number), so one quote's placement can never stand for another's. The speaker is checked too: a name whose
quotes sit under more than one diarised label, or two names on one label, is `listen` for every quote of theirs
(Round 1 has no reliable name-to-label map, so a person rules).
Known limit (named, not fixed): a guest with one quote, or whose every quote sits under the host's label, passes —
with no anchor for the host's label, one label per name proves nothing. The fix is an anchor (the label of the segment
where the host names herself, or one recorded at intake): QUOTE-04.
A pass that fails to parse drops its quotes; any other error (the API down, after the SDK's own retries) is raised,
so Round 1 fails with a standup line, and a re-run (re-drop the audio, by hand) keeps them.
Nothing here writes transcript_start_ms / transcript_end_ms: Phase 2's lookup finds every quote word by word (forced
alignment), searching inside this tape_check placement (REEL-17); times the Brand Team model writes are ignored there.
"""

from __future__ import annotations

from collections import Counter
from itertools import pairwise
from typing import Callable

from rockstar.gates import clip_limits, quote_tape, summary_norm
from rockstar.gates.host_identity import is_host


def _check(quote: dict, tape: quote_tape.Tape) -> quote_tape.Placement:
    return quote_tape.place(quote.get("text", ""), tape)


_FILLERS = {"um", "umm", "uh", "uhh", "uhm", "er", "erm", "ah", "hmm"}
# Toby's review (2026-10-23): only these closed-class words are stutters when doubled. A whitelist, never a blacklist:
# "her her estrogen", "what it is is", "twenty twenty", "fifty fifty", "do not not" are speech, and stay.
_STUTTER = {
    "i", "i'm", "i've", "i'd", "it's", "we", "we're", "you", "you're", "they", "they're", "the", "a", "an", "and",
    "but", "or", "to", "of", "in", "on", "at", "for", "with", "that's", "there's", "my", "if", "when", "because",
}  # fmt: skip
# A word that can end a clause ("Thank you, you were great", "brought it in, in a box") is a stutter across a comma
# only if it can't: these can't (Toby's re-review). With no comma between, the whole _STUTTER list holds.
_STARTS_ONLY = {
    "i", "i'm", "i've", "i'd", "it's", "we", "we're", "you're", "they", "they're", "the", "a", "an", "and", "but",
    "or", "that's", "there's", "my", "if", "when", "because",
}  # fmt: skip
_TERMINAL = (".", "?", "!", ";")
# R1-12 (E18 q02, 2026-10-25): a repeat across a comma is a restart only where the first saying opens a clause. "And I
# think, I think it's" restarts; "we notice what we need, we need more" says two things, and the first "we need"
# closes the clause "what" opened. So the first saying must follow the start, a mark, or one of these words.
# Never a subordinator ("because", "that", "if", "when"): it opens a clause the repeat may close, as "what" did. Real
# restarts after one ("I think that we, we should go") stay: a kept word never breaks ST-10 (Toby, R1-12 #3, #4).
_OPENERS = {"and", "but", "so", "or", "then", "well", "like", "yeah", "yes", "okay", "ok", "now"}


def _drop_filler(out: list[str], tok: str) -> None:
    """A filler leaves; its sentence end moves onto the word before it ("It works, um." -> "It works.")."""
    end = tok.rstrip("\"')”’")[-1:]
    if end in _TERMINAL and out:
        out[-1] = out[-1].rstrip(",") + ("" if out[-1].endswith(_TERMINAL) else end)


def _opens_clause(before: list[str]) -> bool:
    """True where a phrase can open a clause: the text's start, after a mark, or after an _OPENERS word."""
    if not before:
        return True
    last = before[-1].rstrip("\"')”’")
    word = quote_tape.words(last)[-1:]
    return last[-1:] in ",.;:?!—–-" or (bool(word) and word[0] in _OPENERS)


def clean_speech(text: str) -> str:
    """R1-11 (John, 2026-10-23: "cleanup obvious stutters and such sure"): leave out fillers (um, uh …) and a stutter:
    a closed-class word, or a phrase starting with one, said twice in a row ("I I think", "it's, it's", "in the in
    the"), keeping the second saying. Never across a sentence end, never a phrase holding a negation or a number, never
    a word in capitals ("the ER"). Cuts only: the speaker's words, in order (ST-10)."""
    toks: list[str] = []
    cap = False  # a filler that opened a sentence hands its capital to the next word
    for t in text.split():
        w = quote_tape.words(t)
        if len(w) == 1 and w[0] in _FILLERS and not t.strip(",.;:?!").isupper():
            cap = cap or t[:1].isupper()
            _drop_filler(toks, t)  # its comma goes with it: "think, um, it's" -> "think, it's"
            continue
        toks.append(t[:1].upper() + t[1:] if cap else t)
        cap = False
    out: list[str] = []
    i = 0
    while i < len(toks):
        for n in (3, 2, 1):
            first, second = toks[i : i + n], toks[i + n : i + 2 * n]
            a, b = quote_tape.words(" ".join(first)), quote_tape.words(" ".join(second))
            if (
                i + 2 * n <= len(toks)
                and a
                and a == b
                and a[0] in _STUTTER
                and not (n == 1 and first[-1].endswith(",") and a[0] not in _STARTS_ONLY)
                and not (first[-1].endswith(",") and not _opens_clause(out))
                and not quote_tape._negative(a)
                and not any(x.isdigit() for x in a)
                and not any(t.rstrip("\"')”’").endswith(_TERMINAL) for t in first)
            ):
                if toks[i][:1].isupper():
                    toks[i + n] = toks[i + n][:1].upper() + toks[i + n][1:]
                i += n
                break
        else:
            out.append(toks[i])
            i += 1
    return " ".join(out)


RESTORE_MIN_SHARE = 0.7  # of the quote's words: under this, a restore would be a fragment of something else


def restore(p: quote_tape.Placement, tape: quote_tape.Tape) -> str | None:
    """R1-10 (E18 q02, 2026-10-23: Lisa's restore pass put "I" for "no", and the quote was dropped): the code restores a
    quote from the tape, a model never retypes it. Each run is the transcript's own text. Between two runs that
    continue, words the quote put there give way to what was said, and a cut that held a negation is put back; a plain
    filler cut stays cut. A negation just before the quote is put back from the start of its sentence, one just after
    only if no sentence ends first. A join keeps its passages, marked with an ellipsis. A gap is filled only when every
    word in it is the same speaker's as the runs around it; otherwise it is a join (Toby #1: never the host's "Right."
    in a guest's quote). A word wedged in that the tape check read as a jump forward goes: the runs kept are the
    longest chain in the order said. None (it goes to Lisa, as a swap) when it isn't a restore but a rewrite (Toby #2):
    not found, another speaker's turn, a rewritten stretch longer than a mishear, or runs covering under
    RESTORE_MIN_SHARE of its words."""
    if not p.runs or p.off_speaker:
        return None
    rewritten = [q for _, q, kind in p.replaced if kind == "rewrite"] + p.added
    if any(len(x.split()) > quote_tape.MISHEAR_MAX for x in rewritten):
        return None
    runs = _in_order(p.runs)
    if sum(r.length for r in runs) < max(quote_tape.MIN_RUN, RESTORE_MIN_SHARE * len(p.quote_words)):
        return None

    def who(k: int) -> str:
        return tape.times[k][2]

    first, last = runs[0], runs[-1]
    start, end = first.tape_start, last.tape_end
    start = _sentence_start_if_negated(tape, start, who)
    tail = range(end, min(len(tape.words), end + quote_tape.TAIL_WORDS))
    for k in tail:  # "…, not." tacked on: put back only if no sentence ends first (Toby C1)
        if who(k) == who(end - 1) and quote_tape._negative([tape.words[k]]) and not _ends(tape.said(end - 1, k)):
            end = k + 1
    parts = [tape.said(start, first.tape_end)]
    for a, b in pairwise(runs):
        gap = b.tape_start - a.tape_end
        voice = {who(a.tape_end - 1), who(b.tape_start)}
        one_voice = len(voice) == 1 and all(who(k) in voice for k in range(a.tape_end, b.tape_start))
        if 0 <= gap <= quote_tape.CUT_WORDS and one_voice:
            put_there = b.quote_start > a.quote_start + a.length
            if gap and (put_there or quote_tape._negative(tape.words[a.tape_end : b.tape_start])):
                parts.append(tape.said(a.tape_end, b.tape_start))
        else:
            parts.append("…")
        parts.append(tape.said(b.tape_start, b.tape_end if b is not last else end))
    if len(runs) == 1:
        parts = [tape.said(start, end)]
    return " ".join(x for x in parts if x)


_ABBREVIATIONS = {
    "dr",
    "mr",
    "mrs",
    "ms",
    "st",
    "vs",
    "jr",
    "sr",
    "prof",
    "etc",
    "e.g",
    "i.e",
    "approx",
}  # never "no": "No." is a whole answer


def _ends(text: str) -> bool:
    """A sentence ends in this text: a token closing on . ? or !, but not "Dr." and the like (Toby, PR #89: "I asked
    Dr. Smith and she said no, you cannot …" isn't two sentences). A '.' inside a number ("2.5") is no token's end."""
    for tok in text.split():
        bare = tok.rstrip("\"')”’")
        if bare.endswith(("?", "!")) or (bare.endswith(".") and bare[:-1].lower().strip("(") not in _ABBREVIATIONS):
            return True
    return False


def _sentence_start_if_negated(tape: quote_tape.Tape, start: int, who) -> int:
    """Toby C2: a negation cut from just before the quote is put back by starting the quote at the start of ITS
    sentence ("No, you cannot …"), never mid-clause ("no to hormones, so I found …"). The sentence starts after the
    speaker's last . ? or !, or at her turn's start, within CUT_WORDS; out of reach, or no negation in it: unchanged."""
    k, sent = start, None
    while k > 0 and start - k < quote_tape.CUT_WORDS and who(k - 1) == who(start):
        if _ends(tape.said(k - 1, k)):
            sent = k
            break
        k -= 1
    else:
        if k == 0 or who(k - 1) != who(start):
            sent = k  # her turn starts here
    if sent is None or sent == start or not quote_tape._negative(tape.words[sent:start]):
        return start
    return sent


def _in_order(runs: list[quote_tape.Run]) -> list[quote_tape.Run]:
    """The chain of runs, each after the last on the tape, that keeps the most quote words (a handful of runs: n²)."""
    best: list[tuple[int, int]] = []  # per run: (words in the best chain ending here, previous run's index)
    for i, r in enumerate(runs):
        prev = [(best[j][0], j) for j in range(i) if runs[j].tape_end <= r.tape_start]
        w, j = max(prev, default=(0, -1))
        best.append((w + r.length, j))
    i = max(range(len(runs)), key=lambda k: best[k][0])
    chain = []
    while i != -1:
        chain.append(runs[i])
        i = best[i][1]
    return chain[::-1]


def _restored(quote: dict, p: quote_tape.Placement, tape: quote_tape.Tape) -> tuple[dict, quote_tape.Placement] | None:
    """The quote with its words restored from the tape, and its new placement; None if that isn't verbatim either."""
    text = clean_speech(restore(p, tape) or "")
    if not text or quote_tape.words(text) == quote_tape.words(quote.get("text", "")):
        return None  # nothing to restore: the words are already what was said
    p2 = _check({"text": text}, tape)
    if p2.verdict == "not_verbatim":
        return None
    return {**quote, "text": text, "restored_by": "code"}, p2


def _renumber(quotes: list[dict]) -> list[dict]:
    """A missing or repeated id gets the first free `qNN`. Returns what changed: [{"index", "was", "now"}]."""
    taken = {str(q.get("id")) for q in quotes if q.get("id")}
    seen: set[str] = set()
    changed, n = [], 0
    for i, q in enumerate(quotes):
        qid = str(q.get("id")) if q.get("id") else None
        if qid and qid not in seen:
            seen.add(qid)
            q["id"] = qid
            continue
        n += 1
        while f"q{n:02d}" in taken:
            n += 1
        new = f"q{n:02d}"
        taken.add(new)
        seen.add(new)
        changed.append({"index": i, "was": q.get("id"), "now": new})
        q["id"] = new
    return changed


def _speaker_doubts(quotes: list[dict], placed: list[quote_tape.Placement]) -> list[list[str]]:
    """Per quote: why its words may not be its speaker's. A name is trusted with a label only when ALL its single-label
    quotes sit under that one label, and no other name shares it. A majority can't decide: Marcus often picks no host
    quote, so three host lines given to the guest would outvote her one real line (Toby's re-review)."""
    labels: dict[str, set[str]] = {}
    for q, p in zip(quotes, placed, strict=False):
        if p.found and len(p.speakers) == 1:
            labels.setdefault(str(q.get("speaker") or "?"), set()).add(p.speakers[0])
    owner = Counter(lab for labs in labels.values() for lab in labs)
    doubts = []
    for q, _p in zip(quotes, placed, strict=False):
        name = str(q.get("speaker") or "?")
        mine, why = labels.get(name, set()), []
        if len(mine) > 1:
            why.append(f"{name}'s quotes sit under {len(mine)} labels ({', '.join(sorted(mine))}): listen")
        elif mine and owner[next(iter(mine))] > 1:
            why.append(f"{next(iter(mine))} is also another name's label: listen that {name} said it")
        doubts.append(why)
    return doubts


def _record(quote: dict, p: quote_tape.Placement, doubts: list[str] | None = None) -> dict:
    verdict = p.verdict
    if doubts and verdict == "verbatim":
        verdict = "listen"
    quote["tape_check"] = {
        "verdict": verdict,
        "reasons": p.reasons + (doubts or []),
        "start_ms": p.start_ms,
        "end_ms": p.end_ms,
        "spoken_ms": p.spoken_ms,
        "joins": p.joins,
        "speakers": p.speakers,
        "precision": "segment",
    }
    return quote


PENDING_REASON = (
    "Kept whole by the code, not by Lisa: still over the standard reel ceiling after her pass. "
    "A person approves or drops it before posting (long_form pending)."
)


def _span(p: quote_tape.Placement) -> float | None:
    return (p.end_ms - p.start_ms) / 1000 if p.found and p.end_ms > p.start_ms else None


def _length_problem(q: dict, p: quote_tape.Placement, limits: clip_limits.Limits | None) -> str | None:
    if limits is None or p.verdict == "not_verbatim":
        return None
    return clip_limits.too_long(q, _span(p), limits)


def enforce(
    quotes: list[dict],
    segments: list[dict],
    episode_code: str,
    repair: Callable[[dict[str, list[str]]], list[dict]],
    limits: clip_limits.Limits | None = None,
) -> tuple[list[dict], dict]:
    """The gate. `repair(problems)` is Lisa's single pass: {id: [reasons]} → her replacement quotes for those ids."""
    # R1-11: stutters and fillers are cut on both sides, the tape and the quote, so "I I think, um, it's" and
    # "I think, it's" are the same words, and a restore never brings an "um" back. Cuts only: ST-10 holds.
    tape = quote_tape.Tape([{**seg, "text": clean_speech(str(seg.get("text", "")))} for seg in segments])
    report: dict = {"checked": len(quotes), "repaired": [], "dropped": [], "listen": []}
    for q in quotes:
        q["text"] = clean_speech(str(q.get("text", "")))
    renumbered = _renumber(quotes)
    if renumbered:
        report["renumbered"] = renumbered
    placed = [_check(q, tape) for q in quotes]
    for i, (q, p) in enumerate(zip(quotes, placed, strict=False)):
        if p.verdict == "not_verbatim" and (r := _restored(q, p, tape)):  # a listen quote is heard, not rewritten
            report.setdefault("restored_by_code", []).append({"id": q["id"], "was": p.reasons})
            quotes[i], placed[i] = r
    problems = {q["id"]: p.reasons for q, p in zip(quotes, placed, strict=False) if p.verdict == "not_verbatim"}
    too_long: set[str] = set()
    for q, p in zip(quotes, placed, strict=False):
        why = _length_problem(q, p, limits)
        if why:
            problems[q["id"]] = [why]
            too_long.add(q["id"])
    if limits is not None:
        report["ceiling"] = limits.as_dict()
    replacements: dict[str, dict] = {}
    if problems:
        try:
            for q in repair(problems):
                if isinstance(q, dict) and q.get("id") in problems:
                    replacements.setdefault(q["id"], q)  # one replacement per id: the first; it's checked again
        except (ValueError, KeyError, TypeError, AttributeError) as exc:  # her reply didn't parse: drop, recorded
            report["repair_error"] = f"{type(exc).__name__}: {exc}"[:200]
    survivors, checks = [], []
    for q, p in zip(quotes, placed, strict=False):
        qid = q["id"]
        if qid not in problems:
            survivors.append(q)
            checks.append(p)
            continue
        new = replacements.get(qid)
        if new is None:
            what = "too long" if qid in too_long else "not verbatim"
            span1 = _span(p)
            report["dropped"].append(
                {
                    "id": qid,
                    "why": f"{what}; Lisa dropped it or the pass failed",
                    "reasons": problems[qid],
                    "span_s": round(span1, 1) if span1 is not None else None,
                }
            )
            continue
        new["text"] = clean_speech(str(new.get("text", "")))
        p2 = _check(new, tape)
        if p2.verdict == "not_verbatim" and (r := _restored(new, p2, tape)):
            new, p2 = r  # her pass put words back wrong: the tape's own words instead
            report.setdefault("restored_by_code", []).append({"id": qid, "was": "Lisa's reply"})
        if p2.verdict == "not_verbatim":
            report["dropped"].append({"id": qid, "why": "still not verbatim after Lisa's pass", "reasons": p2.reasons})
            continue
        long_why = _length_problem(new, p2, limits)
        span2 = _span(p2)
        if long_why and span2 is not None and span2 <= limits.long_s and not clip_limits.is_long_form(new):
            # John, 2026-10-12 (E13): a quote Lisa kept but couldn't bring under the standard ceiling is not dropped.
            # It's kept whole as long_form PENDING: a person approves it or drops it ("only if it's really a good
            # quote"). The segment-span reading can overstate a cut by most of a segment at each end.
            new["long_form"], new["long_form_reason"], new["long_form_pending"] = True, PENDING_REASON, True
            report.setdefault("long_form_pending", []).append({"id": qid, "span_s": round(span2, 1)})
            long_why = None
        if long_why:
            report["dropped"].append(
                {
                    "id": qid,
                    "why": "still too long after Lisa's pass",
                    "reasons": [long_why],
                    "span_s": round(span2, 1) if span2 is not None else None,
                }
            )
            continue
        report["repaired"].append({"id": qid, "was": problems[qid]})
        survivors.append(new)
        checks.append(p2)
    doubts = _speaker_doubts(survivors, checks)
    for q, d in zip(survivors, doubts, strict=False):
        if q.get("restored_by") == "code":
            # Toby #3: a restore can change what the quote says ("helped" -> "did not help"): a person listens, and
            # its heading and notes were written for the words the model gave.
            d.append("restored from the transcript by the code: listen that it says what its heading and notes say")
        if q.get("long_form_pending"):
            d.append(
                "kept whole as long_form by the code, over the standard ceiling after Lisa's pass: approve or drop"
            )
    kept = [_record(q, p, d) for q, p, d in zip(survivors, checks, doubts, strict=False)]
    cleared = clip_limits.clear_bare_long_form(
        kept
    )  # long_form counts only with a written reason (Marcus's, or Lisa's in a swap)
    if cleared:
        report["long_form_cleared"] = cleared
    if limits is not None:
        for q, p in zip(kept, checks, strict=False):
            q["tape_check"]["span_s"] = round(_span(p) or 0, 1)
            q["tape_check"]["ceiling_s"] = limits.for_quote(q)
        report["lengths"] = {q["id"]: q["tape_check"]["span_s"] for q in kept}
        report["long_form"] = [q["id"] for q in kept if clip_limits.is_long_form(q)]
    report["one_label"] = (
        len(kept) > 1
        and len({s for c in checks for s in c.speakers}) == 1
        and len({str(q.get("speaker")) for q in kept}) > 1
    )
    report["listen"] = [
        {"id": q.get("id"), "reasons": q["tape_check"]["reasons"]}
        for q in kept
        if q["tape_check"]["verdict"] == "listen"
    ]
    pending = [q for q in kept if q.get("long_form_pending")]
    if (
        pending
        and all(is_host(str(q.get("speaker") or "")) for q in kept if not q.get("long_form_pending"))
        and any(not is_host(str(q.get("speaker") or "")) for q in pending)
    ):
        # Toby, condition B: the guest gate counts pending quotes; if they're the guest's only appearance, dropping
        # them leaves a host-only episode that Phase 2's guest gate refuses weeks later. Say it now.
        report["guest_only_via_pending"] = [q["id"] for q in pending if not is_host(str(q.get("speaker") or ""))]
    report["kept"] = len(kept)
    return kept, report


def check_selected(
    quotes: list[dict],
    transcript_fast: dict,
    episode_code: str,
    repair: Callable[[dict[str, list[str]]], list[dict]],
    limits: clip_limits.Limits,
) -> tuple[list[dict], dict, str]:
    """The whole quote check, as Round 1 step 10b runs it, for every caller that picks quotes (Round 1 and
    rockstar/tools/rerun_brand_team.py): the segments get the host-name canonicalisation the brand team's
    transcript had (so
    her name isn't read as a rewrite), every speaker gets one spelling before the speaker check and again after (a
    swap brings its own), then enforce(). Returns (kept quotes, report, standup line). Side effects are the caller's."""
    segments = [
        {**seg, "text": summary_norm.canonicalize_host(seg.get("text", ""))}
        for seg in transcript_fast.get("segments", [])
    ]
    for q in quotes:
        if q.get("speaker"):
            q["speaker"] = summary_norm.canonicalize_speaker(q["speaker"])
    kept, report = enforce(quotes, segments, episode_code, repair, limits)
    for q in kept:
        if q.get("speaker"):
            q["speaker"] = summary_norm.canonicalize_speaker(q["speaker"])
    return kept, report, standup_line(episode_code, report)


def _drop_kind(d: dict) -> str:
    return "too long" if "too long" in d["why"] else "not the speaker's words"


def standup_line(episode_code: str, report: dict) -> str:
    """One line for the standup: what the gate did, so nothing about a quote changes silently."""
    parts = [f"{report['kept']} of {report['checked']} quotes kept"]
    if report.get("restored_by_code"):
        ids = sorted({str(r["id"]) for r in report["restored_by_code"]})
        parts.append("restored from the transcript by the code (listen): " + ", ".join(ids))
    if report["repaired"]:
        parts.append("restored or swapped by Lisa: " + ", ".join(str(r["id"]) for r in report["repaired"]))
    if report["dropped"]:
        parts.append("dropped: " + ", ".join(f"{d['id']} ({_drop_kind(d)})" for d in report["dropped"]))
    if report.get("long_form"):
        parts.append("kept whole as long_form (approve before posting): " + ", ".join(map(str, report["long_form"])))
    if report.get("guest_only_via_pending"):
        parts.append(
            "guest featured only through pending long_form "
            + ", ".join(report["guest_only_via_pending"])
            + ": dropping them leaves the episode host-only"
        )
    if report.get("long_form_pending"):
        parts.append(
            "of those, kept by the code after Lisa's pass (no reason from her): "
            + ", ".join(f"{x['id']} ({x['span_s']:.0f} s)" for x in report["long_form_pending"])
        )
    if report["listen"]:
        parts.append("listen before posting: " + ", ".join(str(x["id"]) for x in report["listen"]))
    if report.get("one_label"):
        parts.append("every quote: one speaker label (diarisation), so every quote is to listen to")
    if report.get("renumbered"):
        parts.append("ids renumbered: " + ", ".join(f"#{r['index'] + 1} -> {r['now']}" for r in report["renumbered"]))
    if report.get("repair_error"):
        parts.append(f"Lisa's pass failed ({report['repair_error'].split(':')[0]})")
    return f"Quote check (ST-10) for {episode_code}: " + "; ".join(parts) + "."
