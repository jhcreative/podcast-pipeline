"""
anthropic_client.py — Brand Team chain + composition calls.

Model: claude-sonnet-4-6  (D-5 decision, 2026-05-21: Sonnet 4.6 for all
Brand Team calls — enough headroom for long transcripts, well within budget.)

Prompt caching strategy:
  The transcript block is marked cache_control: {type: "ephemeral"}.
  All four Brand Team calls share the same transcript prefix, so the cached
  KV is reused across calls 2–4.  Cache hit on a 1-hour transcript (~30K
  tokens) saves ~2–3 seconds and ~$0.10 per episode at Sonnet 4.6 pricing.

Brand Team chain (R1-11, 2026-10-23): Round 1 runs Step 1 only, Marcus's selection, and spends its compute there
(SEO / AEO / GEO, ranked candidates, alternates). The code keeps every quote verbatim (quote_gate). REVIEW_CHAIN,
on request, adds Robert (voice), Dr. Joe (clinical) and Lisa (final QA), each building on the step before.

Functions:
  run_brand_team_chain()   Marcus's selection (R1-11; the full review chain on request) → list[dict] quotes
  compose_apple_summary()  1 call → str (apple_summary.md body)
  (compose_blog_page was REMOVED 2026-09-24 — the blog post is plain code, see
   rockstar/content/blog_post.py + rockstar/content/blog_publish.py, BLOG-02.)
  compose_seo_captions()   1 call → dict (Instagram/LinkedIn/YouTube captions, all reels)

  (compose_thank_you was RETIRED 2026-07-06 — the guest thank-you is a
   deterministic template fill, not a generation. See rockstar/content/thank_you.py + ADR-0010.)

Prompts are loaded from PROMPTS_DIR (default /opt/rockstar-pipeline/prompts/).
D-5 decision: prompts in individual .md files so Heather can tune them
without touching chain logic.
"""

import json
import logging
import os
import re

import anthropic

from rockstar import config
from rockstar.ops import run_ledger  # OBS-01: every model call is recorded through run_ledger.create

logger = logging.getLogger(__name__)

# ── config ─────────────────────────────────────────────────────────────────────

_MODEL = "claude-sonnet-4-6"

_PROMPTS_DIR = config.prompts_dir()

# Brand Team members in chain order.  Each maps to a {name}.md prompt file.
# R1-11 (John, 2026-10-23: "use compute to make best guesstimate of what is most relevant to [the] audience ... with
# SEO/AEO/GEO analysis - not in reviewing or editing direct quotes 5 times ... we already have disclaimers ... on the
# episodes"): Round 1 runs Marcus's selection only. Nothing downstream printed the reviewers' per-quote disclaimers
# or notes; the code's tape check keeps every quote verbatim. REVIEW_CHAIN is the full chain, kept (and tested) so
# a reviewer can come back by naming it.
_BRAND_TEAM_MEMBERS = [
    "brand_team_marcus",
]
REVIEW_CHAIN = ["brand_team_marcus", "brand_team_robert", "brand_team_dr_joe", "brand_team_lisa"]

# Back-off: if a prompt file is missing, we log a warning and skip that member
# rather than crashing the whole chain.  Phase 3 integration tests will catch
# any missing files before production use.

# ── client ─────────────────────────────────────────────────────────────────────

_client: anthropic.Anthropic | None = None


def _get_client() -> anthropic.Anthropic:
    global _client
    if _client is None:
        api_key = os.environ.get("ANTHROPIC_API_KEY", "")
        if not api_key:
            raise RuntimeError("ANTHROPIC_API_KEY not set in environment")
        _client = anthropic.Anthropic(api_key=api_key)
    return _client


# ── prompt loading ─────────────────────────────────────────────────────────────


def _load_prompt(filename: str) -> str:
    """Load a prompt from PROMPTS_DIR.  Raises FileNotFoundError if missing."""
    path = _PROMPTS_DIR / filename
    if not path.exists():
        raise FileNotFoundError(
            f"Prompt file not found: {path}\nExtract prompts from podcast_manager_agent_v1_3.md per D-5 decision."
        )
    return path.read_text(encoding="utf-8").strip()


# ── shared transcript block ────────────────────────────────────────────────────


def _transcript_user_block(transcript_text: str) -> dict:
    """
    Return a user message content block for the transcript with cache_control.
    This block is identical across all four Brand Team calls, so the API
    caches the KV after the first call and reuses it for calls 2–4.
    """
    return {
        "type": "text",
        "text": (f"Here is the episode transcript:\n\n<transcript>\n{transcript_text}\n</transcript>"),
        "cache_control": {"type": "ephemeral"},
    }


# ── helpers ────────────────────────────────────────────────────────────────────


# Matches ```json ... ``` or ``` ... ``` (with or without language tag).
# Compiled at module load — shared across all Brand Team calls.
# re.IGNORECASE: handles ```JSON, ```Json, etc.
# Non-greedy [\s\S]*? : picks the first/innermost fence when model produces multiple.
# re.search (not re.match): handles preamble text before the fence, e.g.
#   "Here is the JSON:\n```json\n{...}\n```"
_JSON_FENCE_RE = re.compile(r"```[ \t]*(?:json)?[ \t]*\n([\s\S]*?)\n?[ \t]*```", re.IGNORECASE)
_OPEN_FENCE_RE = re.compile(r"^[^`]*```[ \t]*(?:json)?[ \t]*\n", re.IGNORECASE)


def _strip_json_fences(raw: str) -> str:
    """Strip markdown code fences if the model wrapped the JSON in them.

    Handles: preamble text, case variants (```JSON, ``` json),
    plain ``` with no language hint, and multiline JSON bodies.
    Falls through unchanged if no fence is found (plain JSON response).
    """
    raw = raw.strip()
    m = _JSON_FENCE_RE.search(raw)
    if m:
        return m.group(1).strip()
    # R1-03 (E32, 2026-10-01): an OPENING fence with no closing one (a reply cut off, or a model that
    # forgot to close it) fell through unchanged, so json.loads saw "```json…" and the step was dropped.
    # Strip the opening fence line; if the JSON is complete it parses, and if it was truncated it still
    # fails, honestly, as non-JSON.
    m = _OPEN_FENCE_RE.match(raw)
    if m:
        return raw[m.end() :].strip()
    return raw


_STRAY_CLOSERS_MAX = 8
_CAPTION_TRIES = 3


def _loads_lenient(raw: str, step: str = "") -> object:
    """json.loads after the fences are stripped; then the first '{' to the last '}' (the E27 fix: prose after the JSON,
    or backticks inside it that cut the fence match); then one known slip mended: a stray closing brace or bracket
    where a ',' or the next key belongs (E25 Robert `…"}}}, {"id"…`, E18 Dr. Joe and the SEO captions, 2026-10-22/23).
    Each mend deletes the one closer the parser stopped on, up to _STRAY_CLOSERS_MAX times; anything else is raised.
    A mended reply is recorded in the ledger (`json_mended`). Whatever it returns is still checked by its caller: the
    quotes go through the tape check, a caption entry needs all three platforms (Toby #7). R1-10."""
    body = _strip_json_fences(raw)
    try:
        return json.loads(body)
    except json.JSONDecodeError as exc:
        first = exc
    start, end = raw.find("{"), raw.rfind("}")
    if start != -1 and end > start:
        body = raw[start : end + 1]
        try:
            return json.loads(body)
        except json.JSONDecodeError:
            pass
    for mends in range(_STRAY_CLOSERS_MAX + 1):  # the body is known bad here, so the first pass only mends
        try:
            out = json.loads(body)
        except json.JSONDecodeError as exc:
            k = exc.pos
            if exc.msg == "Extra data" and body[k : k + 1] == ",":
                k = len(body[:k].rstrip()) - 1  # closed too early: the closer before the ',' is the stray one
            if not (0 <= k < len(body) and body[k] in "}]"):
                raise first from None
            body = body[:k] + body[k + 1 :]
            continue
        logger.warning(
            "JSON mended (%s): %d stray closer(s) removed; first error %s at char %d", step, mends, first.msg, first.pos
        )
        run_ledger.record("json_mended", step=step, closers=mends, error=first.msg, pos=first.pos)
        return out
    raise first


def _metadata_suffix(episode_metadata: dict | None) -> str:
    if not episode_metadata:
        return ""
    meta_lines = "\n".join(f"  {k}: {v}" for k, v in episode_metadata.items())
    return f"\n\nEpisode metadata:\n{meta_lines}"


# ── Brand Team chain ───────────────────────────────────────────────────────────


# R1-03: 4096 could cut a 5-quote review mid-JSON. 16384 (2026-10-12): with QUOTE-01's and CLIP-01c's rules in her
# prompt, Lisa wrote her working in prose first and hit 8192 twice on E6, so her step was SKIPPED. The headroom costs
# nothing unless used; _NO_WORKING tells every step to keep the working out of the reply.
_BRAND_TEAM_MAX_TOKENS = 16384
_NO_WORKING = " No preamble and no working notes: do your checking silently, and reply with the JSON alone."


def run_brand_team_chain(
    transcript_text: str,
    episode_metadata: dict | None = None,
    report: dict | None = None,
    members: list[str] | None = None,
) -> list[dict]:
    """
    Sequential Brand Team chain over `members` (default _BRAND_TEAM_MEMBERS: Marcus's selection only, R1-11).
    REVIEW_CHAIN, the full four, is:

      Step 1 — Marcus (SEO):     transcript → selects 3–5 quotes → quotes_v1 JSON
      Step 2 — Robert (voice):   transcript + quotes_v1 → voice review → quotes_v2 JSON
      Step 3 — Dr. Joe (clin.):  transcript + quotes_v2 → clinical review → quotes_v3 JSON
      Step 4 — Lisa (final QA):  transcript + quotes_v3 → final clean quotes.json

    The transcript block is marked cache_control so it's cached across calls 2–4.
    Returns the last member's list of quote dicts (Marcus's selection in Round 1).

    R1-03 (E32, 2026-10-01): Dr. Joe's clinical review came back unparseable and the chain silently carried
    Robert's quotes forward. Lisa's final note then read "No Dr. Joe flags" about a review that never ran.
    Now a step that returns non-JSON is retried ONCE, and a step that is still unparseable is named in
    `report["skipped"]` (the caller records it in quotes.json and the Round-1 log), never dropped silently.
    """
    if report is None:
        report = {}
    report.setdefault("skipped", [])
    report.setdefault("retried", [])
    client = _get_client()
    transcript_block = _transcript_user_block(transcript_text)
    meta_suffix = _metadata_suffix(episode_metadata)
    current_quotes_json: str = ""  # accumulates between steps

    def _request(member: str, step: int, system_prompt: str, user_parts: list, label: str = "") -> dict | None:
        """One brand-team request with its single retry on non-JSON; None when still unparseable."""
        parsed = None
        for try_no in (1, 2):
            raw = ""
            try:
                response = run_ledger.create(
                    client,
                    step=f"brand_team.{member.removeprefix('brand_team_')}{label}",
                    prompt=f"{member}.md",
                    attempt=try_no,
                    model=_MODEL,
                    max_tokens=_BRAND_TEAM_MAX_TOKENS,
                    system=system_prompt,
                    messages=[{"role": "user", "content": user_parts}],
                )
                raw = response.content[0].text
                if getattr(response, "stop_reason", None) == "max_tokens":
                    # The reply's size, kept with the retry: the next skip shows whether it was length or format.
                    out_tokens = getattr(getattr(response, "usage", None), "output_tokens", None)
                    logger.warning(
                        "Brand Team step %d (%s) hit max_tokens (try %d): %d chars, %s output tokens, opens %r",
                        step + 1,
                        member,
                        try_no,
                        len(raw),
                        out_tokens,
                        raw[:60],
                    )
                    report.setdefault("max_tokens", []).append(
                        {"member": member, "try": try_no, "chars": len(raw), "output_tokens": out_tokens}
                    )
                parsed = _loads_lenient(raw, member)
                if not isinstance(parsed, dict) or not isinstance(parsed.get("quotes"), list):
                    raise json.JSONDecodeError("no 'quotes' array", raw[:80], 0)
                break
            except json.JSONDecodeError as exc:
                logger.error(
                    "Brand Team step %d (%s) returned non-JSON (try %d): %.200s",
                    step + 1,
                    member,
                    try_no,
                    raw,
                )
                # E25 (2026-10-22): Dr. Joe failed 4 of 4 tries and the first 200 chars were valid JSON, so the cause
                # was out of sight. Where the parse broke says whether it's a stray quote mark, a note after the
                # JSON, or a cut-off reply; the ledger gets the position and size, never the words.
                body = _strip_json_fences(raw)
                logger.error(
                    "Brand Team step %d (%s) parse error: %s at char %d of %d; around it: %r",
                    step + 1,
                    member,
                    exc.msg,
                    exc.pos,
                    len(body),
                    body[max(0, exc.pos - 80) : exc.pos + 80],
                )
                run_ledger.record(
                    "brand_team_unparsed", member=member, attempt=try_no, error=exc.msg, pos=exc.pos, chars=len(body)
                )
                parsed = None
                if try_no == 1:
                    report["retried"].append(member)
            except Exception as exc:
                logger.error("Brand Team step %d (%s) failed: %s", step + 1, member, exc)
                raise  # Let the worker's retry logic handle transient API errors

        return parsed

    for step, member in enumerate(members or _BRAND_TEAM_MEMBERS):
        try:
            system_prompt = _load_prompt(f"{member}.md")
        except FileNotFoundError as exc:
            logger.warning("skipping Brand Team step %d (%s): %s", step + 1, member, exc)
            # OBS-01: a missing prompt used to skip a member with only a log line — the clinical review could
            # vanish unnoticed. The ledger names it.
            run_ledger.record(
                "step",
                phase="round_1",
                step=f"10.{member.removeprefix('brand_team_')}",
                name=f"brand_team.{member.removeprefix('brand_team_')}",
                outcome="skipped",
                detail="prompt file missing",
                duration_ms=0,
            )
            report["skipped"].append(member)
            continue

        logger.info("Brand Team step %d: %s", step + 1, member)

        # User message:
        #   1. Cached transcript block (same bytes every call → cache hit on steps 2–4)
        #   2. Prior step's output (different each call, not cached — tells the member
        #      what the previous reviewer produced)
        #   3. Short per-step instruction
        user_parts: list[dict] = [transcript_block]

        if step == 0:
            # Marcus: fresh selection, no prior quotes
            user_parts.append(
                {
                    "type": "text",
                    "text": (
                        "Select the number of quotes your instructions give, from this transcript. "
                        f"Return ONLY valid JSON.{_NO_WORKING}{meta_suffix}"
                    ),
                }
            )
        else:
            # Robert, Dr. Joe, Lisa: receive prior step's quotes for review
            step_instructions = {
                1: "Review the quotes below for voice fidelity per your instructions. "
                "Return the full updated quotes array as ONLY valid JSON.",
                2: "Review the quotes below for clinical accuracy per your instructions. "
                "Return the full updated quotes array as ONLY valid JSON.",
                3: "Apply your final QA checklist to the quotes below. "
                "Return the final clean quotes.json as ONLY valid JSON.",
            }
            user_parts.append(
                {
                    "type": "text",
                    "text": (
                        f"Prior step output (quotes so far):\n\n"
                        f"```json\n{current_quotes_json}\n```\n\n"
                        f"{step_instructions.get(step, 'Review and return updated quotes as ONLY valid JSON.')}"
                        f"{_unreviewed_note(current_quotes_json) if member == 'brand_team_lisa' else ''}"
                        f"{_NO_WORKING}{meta_suffix}"
                    ),
                }
            )

        parsed = _request(member, step, system_prompt, user_parts)

        if parsed is None:
            # Still unparseable after the retry: carry the prior output forward, and SAY SO.
            report["skipped"].append(member)
            logger.error("Brand Team step %d (%s) SKIPPED: no valid JSON after retry", step + 1, member)
            continue
        if member in _REVIEWERS and current_quotes_json:
            # E34, 2026-10-13: Robert returned 1 of Marcus's 5 quotes ("Do not remove quotes — only flag them" in his
            # prompt notwithstanding), so Joe reviewed 1 and Lisa rebuilt the set from the transcript. A reviewer flags;
            # only Lisa keeps or cuts. A reviewer's reply is a SUBSET of what it was given (Toby): anything else is set
            # aside. What's left out goes on unchanged, marked not_reviewed_by, and it's said.
            before = json.loads(current_quotes_json)
            missing, mangled = _reviewer_gaps(before, parsed)
            if mangled:
                report.setdefault("reviewer_mangled", []).append(member)
                logger.warning("Brand Team: %s returned ids it wasn't given (or none); reply set aside", member)
                parsed["quotes"] = []
            if missing and member == "brand_team_dr_joe":
                # The clinical review can't be partial: ask Joe once more, for just those quotes.
                only = {"quotes": [q for q in before.get("quotes", []) if q.get("id") in missing]}
                again = _request(
                    member,
                    step,
                    system_prompt,
                    [
                        transcript_block,
                        {
                            "type": "text",
                            "text": (
                                "Prior step output (quotes so far):\n\n"
                                f"```json\n{json.dumps(only, ensure_ascii=False)}\n```\n\n"
                                f"{step_instructions[step]} Review every one of these quotes.{_NO_WORKING}{meta_suffix}"
                            ),
                        },
                    ],
                    label=".missing",
                )
                if again:
                    back, bad = _reviewer_gaps(only, again)
                    if not bad:
                        order = [q.get("id") for q in before.get("quotes", [])]
                        parsed["quotes"] = sorted(
                            parsed["quotes"] + again["quotes"],
                            key=lambda q: order.index(q.get("id")) if q.get("id") in order else len(order),
                        )
                        missing = back
            if missing:
                _put_back(before, parsed, missing, member)
                report.setdefault("reviewer_dropped", {}).setdefault(member, []).extend(str(i) for i in missing)
                logger.warning(
                    "Brand Team: %s left out %s; carried forward unchanged, marked not reviewed by them",
                    member,
                    ", ".join(map(str, missing)),
                )
        if member == "brand_team_dr_joe" and current_quotes_json:
            restored = _keep_quote_text(json.loads(current_quotes_json), parsed)
            if restored:
                report.setdefault("joe_text_restored", []).extend(restored)
                logger.warning(
                    "Brand Team: Dr. Joe changed the text of %s; restored (ST-10: he flags, never edits)",
                    ", ".join(restored),
                )
        if step == 0 and isinstance(parsed.get("alternates"), list):
            # R1-11: Marcus's ranked runners-up. Round 1's top-up draws on them before it asks for more.
            report["alternates"] = [q for q in parsed.pop("alternates") if isinstance(q, dict)]
        current_quotes_json = json.dumps(parsed, ensure_ascii=False)
        logger.info("  step %d (%s): %d quotes", step + 1, member, len(parsed.get("quotes", [])))

    if not current_quotes_json:
        logger.error("Brand Team chain produced no output — all steps failed or skipped")
        return []

    try:
        final = json.loads(current_quotes_json)
        quotes = final.get("quotes", [])
    except Exception:
        logger.error("Brand Team final output unparseable: %.200s", current_quotes_json)
        return []

    logger.info("Brand Team chain complete: %d approved quotes", len(quotes))
    return quotes


_REVIEWERS = ("brand_team_robert", "brand_team_dr_joe")  # they flag; Lisa (step 4) is the only one who cuts


def _reviewer_gaps(before: dict, after: dict) -> tuple[list, bool]:
    """(ids the reviewer left out, mangled). Mangled: the reply has a quote with no id or an id it wasn't given, so it
    can't be a reviewer's subset; the caller sets the reply aside and every quote counts as left out."""
    ids = [q.get("id") for q in before.get("quotes", []) if isinstance(q, dict)]
    reply = after.get("quotes", [])
    reply_ids = [q.get("id") if isinstance(q, dict) else None for q in reply]
    if any(i is None or i not in ids for i in reply_ids) or len(set(reply_ids)) != len(reply_ids):  # repeats too
        return [i for i in ids if i], True
    got = {q["id"] for q in reply}
    return [i for i in ids if i and i not in got], False


def _put_back(before: dict, after: dict, ids: list, member: str) -> None:
    """Put the left-out quotes back, unchanged and marked not_reviewed_by, in their order from `before`."""
    short = member.removeprefix("brand_team_")
    prev = {q.get("id"): q for q in before.get("quotes", []) if isinstance(q, dict)}
    for i in ids:
        q = json.loads(json.dumps(prev[i]))
        q["not_reviewed_by"] = sorted(set(q.get("not_reviewed_by", [])) | {short})
        after["quotes"].append(q)
    order = [q.get("id") for q in before.get("quotes", []) if isinstance(q, dict)]
    after["quotes"].sort(key=lambda q: order.index(q.get("id")) if q.get("id") in order else len(order))


def _unreviewed_note(quotes_json: str) -> str:
    """Lisa's instruction names the quotes a reviewer never saw (Toby: don't let them through as if reviewed)."""
    try:
        quotes = json.loads(quotes_json).get("quotes", [])
    except (ValueError, AttributeError):
        return ""
    gaps = [
        f"{q.get('id')} (not reviewed by {', '.join(q['not_reviewed_by'])})"
        for q in quotes
        if isinstance(q, dict) and q.get("not_reviewed_by")
    ]
    return (
        (
            "\n\nNot every reviewer saw every quote: " + "; ".join(gaps) + ". Check those claims yourself; one you "
            "can't stand behind is swap or drop."
        )
        if gaps
        else ""
    )


def _keep_quote_text(before: dict, after: dict) -> list[str]:
    """QUOTE-01 AC 2 (ST-10): Dr. Joe reviews quotes and never edits them. Any quote whose `text` came back changed gets
    the text it went in with; returns the ids restored. (Quotes he dropped or added are Lisa's to see; he's told
    not to.)
    Matched by id: a quote he re-ids, or one with no id, isn't restored here. Round 1's verbatim gate (quote_gate,
    step 10b) is the backstop: it checks every quote by position against the tape."""
    was = {q.get("id"): q.get("text") for q in before.get("quotes", []) if isinstance(q, dict)}
    restored = []
    for q in after.get("quotes", []):
        if isinstance(q, dict) and q.get("id") in was and q.get("text") != was[q.get("id")]:
            q["text"] = was[q.get("id")]
            restored.append(str(q.get("id")))
    return restored


def restore_or_swap(
    transcript_text: str, quotes: list[dict], problems: dict[str, list[str]], episode_metadata: dict | None = None
) -> list[dict]:
    """QUOTE-01 AC 7 (and CLIP-01c's trim pass): Lisa's ONE pass over the quotes that failed a Phase 1 check. Each
    problem quote comes with its reasons (words not on the tape, a reorder, too long …). She restores the speaker's
    own words, cuts it, or swaps in another verbatim passage — or drops it. Returns her replacements for those ids
    only (a quote she drops is absent). The caller checks them again; there is no second pass."""
    client = _get_client()
    failing = [q for q in quotes if q.get("id") in problems]
    lines = []
    for q in failing:
        lines.append(f"- {q.get('id')} ({q.get('speaker')}): " + "; ".join(problems[q["id"]]))
    instruction = (
        "These quotes failed the code's check against the transcript. For EACH one, return a corrected quote with the "
        "same id: restore the speaker's exact words from the transcript (cuts and joins of their own passages only, "
        "in the order said, no bridging words), or swap in a different verbatim passage of theirs that makes the "
        "point, or leave it out to drop it. A quote that is too long: cut it, swap it, or, only if it's really a good "
        'quote, keep it whole with "long_form": true and a long_form_reason (never over '
        "long_form_quote_ceiling_seconds). Never return a too-long quote long and unmarked: cut it to fit, or mark it. "
        "Keep every other field; a swap needs its own heading and reel_hook.\n\n"
        "Problems:\n" + "\n".join(lines) + "\n\n"
        f"The quotes:\n```json\n{json.dumps({'quotes': failing}, ensure_ascii=False)}\n```\n\n"
        'Return ONLY valid JSON: {"quotes": [...]} with the corrected quotes.'
        + _NO_WORKING
        + _metadata_suffix(episode_metadata)
    )
    response = run_ledger.create(
        client,
        step="brand_team.lisa_restore",
        prompt="brand_team_lisa.md",
        attempt=1,
        model=_MODEL,
        max_tokens=_BRAND_TEAM_MAX_TOKENS,
        system=_load_prompt("brand_team_lisa.md"),
        messages=[
            {
                "role": "user",
                "content": [_transcript_user_block(transcript_text), {"type": "text", "text": instruction}],
            }
        ],
    )
    parsed = _loads_lenient(response.content[0].text, "lisa_restore")
    out = [q for q in parsed.get("quotes", []) if isinstance(q, dict) and q.get("id") in problems]
    logger.info("Brand Team: Lisa's restore-or-swap pass returned %d of %d", len(out), len(failing))
    return out


# ── episode title ──────────────────────────────────────────────────────────────


def compose_title(
    transcript_text: str,
    episode_metadata: dict | None = None,
    quotes: list[dict] | None = None,
) -> dict:
    """
    Generate the episode title as STRUCTURED data — the dedicated Phase-1 title
    step (TITLE-01). Returns:

        {"hook": str, "topic": str, "title": str}

    where `title` is the house format "{hook} | {topic}", guest-featured per the
    brand rule, true to voice (BP-4).

    Why structured, not a prose scrape: round_1 used to take line 0 of the Apple
    summary's H1 and split on " · ". E29 (2026-06-23) put a "*Pre-write note:*"
    line ABOVE the H1, so line 0 was the note and the title silently fell back to
    "TBD". A JSON field has no "line 0" to capture the wrong thing, and the
    fence-strip + brace-slice extraction below sails past any leading commentary
    the model emits. Preamble cannot corrupt the result.

    `title` is reassembled here from hook/topic, so even if the model returns the
    two parts but forgets the joined form, the canonical "Hook | Topic" still
    comes back. Raises on API error and on an unparseable / empty response —
    Phase 1 must FAIL on a bad title, never default to a placeholder (DOD-5).
    """
    client = _get_client()
    system_prompt = _load_prompt("title.md")

    user_message = (
        "Here is the episode transcript:\n\n"
        f"<transcript>\n{transcript_text}\n</transcript>" + _metadata_suffix(episode_metadata)
    )
    if quotes:
        # The selected Brand-Team quotes surface the episode's sharpest moments —
        # useful raw material for the hook. Optional: title generation works
        # without them (reprocess paths may not pass quotes).
        quote_lines = "\n".join(
            f"  - {q.get('speaker', 'Unknown')}: {q.get('quote_text', q.get('text', ''))}" for q in quotes
        )
        user_message += f"\n\nSelected quotes:\n{quote_lines}"
    user_message += '\n\nReturn ONLY valid JSON: {"hook": "...", "topic": "..."}.'

    raw = ""
    try:
        response = run_ledger.create(
            client,
            step="title",
            prompt="title.md",
            model=_MODEL,
            max_tokens=1024,  # a title is tiny; this is generous headroom
            system=system_prompt,
            messages=[{"role": "user", "content": user_message}],
        )
        raw = response.content[0].text
        parsed = _parse_title_json(raw)
    except json.JSONDecodeError as exc:
        # No silent default. A title we cannot parse is a failed title, and the
        # gate downstream would reject "TBD" anyway — fail here, loudly, with the
        # raw response in the log so we can see what the model actually said.
        logger.error(
            "compose_title: unparseable response (len=%d stop=%s): %.400s",
            len(raw),
            response.stop_reason if "response" in dir() else "unknown",
            raw,
        )
        raise RuntimeError("compose_title: model did not return parseable title JSON") from exc
    except Exception as exc:
        logger.error("compose_title: API error: %s", exc)
        raise

    hook = (parsed.get("hook") or "").strip()
    topic = (parsed.get("topic") or "").strip()
    if not hook or not topic:
        # Structurally valid JSON but missing the fields we require. Still a
        # failed title — do not assemble a half-empty "Hook | " and pass it on.
        raise RuntimeError(f"compose_title: response missing hook/topic (hook={hook!r} topic={topic!r})")
    title = f"{hook} | {topic}"
    logger.info("compose_title: %r", title)
    return {"hook": hook, "topic": topic, "title": title}


def _parse_title_json(raw: str) -> dict:
    """Extract the title JSON object from a model response, preamble and all.

    Two passes, same robustness ladder compose_seo_captions uses: strip code
    fences first (re.search skips any leading note), then if that still doesn't
    parse, slice from the first '{' to the last '}'. Either pass tolerates the
    E29 '*Pre-write note:*' style commentary before the JSON. Raises
    json.JSONDecodeError if neither pass yields valid JSON."""
    cleaned = _strip_json_fences(raw)
    try:
        return json.loads(cleaned)
    except json.JSONDecodeError:
        start, end = raw.find("{"), raw.rfind("}")
        if start != -1 and end > start:
            return json.loads(raw[start : end + 1])
        raise


# ── Apple Podcasts summary ─────────────────────────────────────────────────────


def _whole_text(response, step: str) -> str:
    """The reply's text, refused if the model stopped at max_tokens: a cut-off FAQ or summary is a half-sentence on
    the page, and nothing downstream can tell (E13, 2026-10-12: two of four FAQ runs ended "…her husband John" and
    "…nourish the endocannab", and both reached the blog draft). Raising lets the worker retry the step."""
    text = response.content[0].text.strip()
    if getattr(response, "stop_reason", None) == "max_tokens":
        raise RuntimeError(f"{step}: the model hit max_tokens ({len(text)} chars written) -- output cut off, refused")
    return text


def compose_apple_summary(
    transcript_text: str,
    episode_metadata: dict | None = None,
    quotes: list[dict] | None = None,
    feedback: str = "",
) -> str:
    """
    Compose the Apple Podcasts episode summary / description.
    Returns the plain-text / Markdown body to be written as apple_summary.md.
    """
    client = _get_client()
    system_prompt = _load_prompt("apple_summary.md")

    metadata_suffix = ""
    if episode_metadata:
        meta_lines = "\n".join(f"  {k}: {v}" for k, v in episode_metadata.items())
        metadata_suffix = f"\n\nEpisode metadata:\n{meta_lines}"

    quotes_suffix = ""
    if quotes:
        # R1-03 (E32): the Brand Team writes `text` and `heading` (E27+). This read the E23-era
        # `quote_text_clean`/`topic`, sent five empty lines, and the model wrote "No Brand Team quotes were
        # supplied". Same fallback order as blog_post.quote_text. An empty quote is refused, never sent.
        lines = []
        for i, q in enumerate(quotes, 1):
            topic = (q.get("heading") or q.get("topic") or "").strip()
            text = (q.get("text") or q.get("quote_text_clean") or "").strip()
            if not text:
                raise ValueError(f"compose_apple_summary: quote {i} has no text (keys: {sorted(q)})")
            speaker = (q.get("speaker") or "").strip()
            lines.append(f'  {i}. [{topic}] {speaker + ": " if speaker else ""}"{text}"')
        quotes_suffix = "\n\nBrand Team selected quotes (use to anchor SEO check):\n" + "\n".join(lines)

    response = run_ledger.create(
        client,
        step="apple_summary",
        prompt="apple_summary.md",
        model=_MODEL,
        max_tokens=1500,
        system=system_prompt,
        messages=[
            {
                "role": "user",
                "content": [
                    _transcript_user_block(transcript_text),
                    {
                        "type": "text",
                        "text": (
                            "Write the Apple Podcasts episode summary for this episode."
                            + metadata_suffix
                            + quotes_suffix
                            + (
                                f"\n\nA first draft was refused by the checks: {feedback}\nWrite it again in the "
                                f"exact shape of the template; the About section's heading is one plain line, "
                                f"'About <name>', then the bio."
                                if feedback
                                else ""
                            )
                        ),
                    },
                ],
            }
        ],
    )

    result = _whole_text(response, "compose_apple_summary")
    logger.info("compose_apple_summary: %d chars", len(result))
    return result


# ── Blog page ──────────────────────────────────────────────────────────────────


def compose_faq(
    transcript_text: str,
    apple_summary: str,
    episode_metadata: dict | None = None,
) -> str:
    """
    Generate 3–5 FAQ Q&A pairs from the episode transcript.
    Returns plain text in faq.md format (Q:/A: pairs).
    """
    client = _get_client()
    system_prompt = _load_prompt("faq.md")

    context = f"Apple Summary:\n{apple_summary}"
    if episode_metadata:
        meta_lines = "\n".join(f"  {k}: {v}" for k, v in episode_metadata.items())
        context = f"Episode metadata:\n{meta_lines}\n\n" + context

    response = run_ledger.create(
        client,
        step="faq",
        prompt="faq.md",
        model=_MODEL,
        max_tokens=2048,  # five Q/A pairs run ~1,000 tokens; 1024 cut half of E13's runs mid-sentence
        system=system_prompt,
        messages=[
            {
                "role": "user",
                "content": [
                    _transcript_user_block(transcript_text),
                    {"type": "text", "text": context},
                ],
            }
        ],
    )

    result = _whole_text(response, "compose_faq")
    logger.info("compose_faq: %d chars", len(result))
    return result


# compose_blog_page() was removed 2026-09-24 (BLOG-02b). It had the model write DropInBlog
# HTML for a person to paste into BigCommerce. rockstarblends.com is Tailor now, and the post
# is built in plain code (blog_post.build_post) and written as a draft through the API
# (blog_publish). Same reasoning as compose_thank_you below; git keeps the old function.


# The guest thank-you is a template fill, not a model call: thank_you.build_draft (ADR-0010).
# log: docs/carry-forward/2026-10-13-remodel.md#thank-you


# ── SEO captions ───────────────────────────────────────────────────────────────


def compose_card_captions(
    guest_name: str,
    about_guest: str,
    episode_title: str,
    quotes: list[dict],
) -> dict:
    """
    Generate the model-authored parts of the five quote-card Instagram captions.

    One API call per episode.  Returns:
      {"guest_intro": str, "posts": {"q01": {"opening": str, "hashtags": [...]}, ...}}

    The model writes ONLY the guest intro, the per-post opening line, and the
    hashtags.  The connect line, the listen line and the layout are assembled
    deterministically by rockstar/cards/make_captions.py — a model asked to write a
    fixed line will eventually reword it, and this one carries the guest's name.

    `guest_intro` comes back as the literal string "BIO_PENDING" when about_guest
    is a placeholder.  That is deliberate: an absent bio must surface as a gap the
    caller marks for manual fill, never as a bio invented for a real person.

    Raises on API error; returns {} on unparseable JSON so the caller can fail
    loudly with the episode named rather than write half a caption set.
    """
    client = _get_client()
    system_prompt = _load_prompt("quote_card_captions.md")

    parts = [
        f"guest_name: {guest_name}",
        f"episode_title: {episode_title}",
        "",
        "about_guest:",
        about_guest.strip(),
        "",
        "quotes:",
    ]
    for q in quotes:
        parts.append(
            f"  - id: {q.get('id')}\n    speaker: {q.get('speaker', 'Unknown')}\n    text: {q.get('text', '')}"
        )
    user_message = "\n".join(parts) + "\n\nReturn ONLY valid JSON."

    raw = ""
    try:
        response = run_ledger.create(
            client,
            step="card_captions",
            prompt="quote_card_captions.md",
            model=_MODEL,
            max_tokens=4096,
            system=system_prompt,
            messages=[{"role": "user", "content": user_message}],
        )
        raw = response.content[0].text
        result = json.loads(_strip_json_fences(raw))
        logger.info("compose_card_captions: %d post entries", len(result.get("posts", {})))
        return result
    except json.JSONDecodeError:
        # Same brace-slice fallback as compose_seo_captions — the JSON body is
        # usually intact even when the fence is not.
        start, end = raw.find("{"), raw.rfind("}")
        if start != -1 and end > start:
            try:
                return json.loads(raw[start : end + 1])
            except json.JSONDecodeError:
                pass
        logger.error("compose_card_captions: non-JSON response: %.400s", raw)
        return {}
    except Exception as exc:
        logger.error("compose_card_captions: API error: %s", exc)
        raise


def compose_cover_titles(episode_title: str, quotes: list[dict], feedback: str = "") -> dict:
    """
    CARD-04: draft the title on each quote carousel's cover slide.

    One call per episode.  Returns {"q01": "...", ...}, or {} on unparseable JSON so
    the caller fails with the episode named.  rockstar/cards/cover_titles.py gates every
    title; `feedback` carries the gate failures of a first attempt into one retry.
    """
    client = _get_client()
    system_prompt = _load_prompt("cover_titles.md")
    parts = [f"episode_title: {episode_title}", "", "quotes:"]
    for q in quotes:
        parts.append(
            f"  - id: {q.get('id')}\n    speaker: {q.get('speaker', 'Unknown')}\n    text: {q.get('text', '')}"
        )
    if feedback:
        parts += [
            "",
            "These titles were rejected by the checks. Write a new title for every quote listed above:",
            feedback,
        ]
    user_message = "\n".join(parts) + "\n\nReturn ONLY valid JSON."
    raw = ""
    try:
        response = run_ledger.create(
            client,
            step="cover_titles",
            prompt="cover_titles.md",
            attempt=2 if feedback else 1,
            model=_MODEL,
            max_tokens=1024,
            system=system_prompt,
            messages=[{"role": "user", "content": user_message}],
        )
        raw = response.content[0].text
        result = json.loads(_strip_json_fences(raw))
        return result.get("titles", {}) if isinstance(result, dict) else {}
    except json.JSONDecodeError:
        logger.error("compose_cover_titles: non-JSON response: %.400s", raw)
        return {}
    except Exception as exc:
        logger.error("compose_cover_titles: API error: %s", exc)
        raise


def rewrite_quote_titles(episode_title: str, quotes: list[dict], bad: dict) -> dict:
    """TITLE-02: new titles for the quotes whose heading broke a title rule. `bad` is {id: (heading, rule broken)},
    as quote_title.ensure passes it. Returns {id: title}; quote_title re-checks every one."""
    asked = [q for q in quotes if q.get("id") in bad]
    feedback = "\n".join(f"- {i}: {h!r} was rejected: {why}" for i, (h, why) in bad.items())
    return compose_cover_titles(episode_title, asked, feedback=feedback)


def compose_seo_captions(
    quotes: list[dict],
    episode_title: str,
    apple_url: str,
    spotify_url: str,
    blog_post_url: str,
    episode_metadata: dict | None = None,
) -> dict:
    """
    Generate Instagram, LinkedIn, and YouTube captions for up to 5 quote reels.

    One API call produces captions for all reels.  Returns a dict keyed by
    reel index (string "1"–"5"), each value having keys "instagram", "linkedin",
    "youtube".

    Example return value:
      {
        "1": {"instagram": "...", "linkedin": "...", "youtube": "..."},
        "2": {...},
        ...
      }

    Keys missing after _CAPTION_TRIES tries are missing from the dict: the caller asks again per reel, and a reel
    still without captions fails the job (R1-10: never delivered empty). An API error is raised.
    """
    client = _get_client()
    system_prompt = _load_prompt("seo_captions.md")

    context_parts = [
        f"episode_title: {episode_title}",
        f"apple_url: {apple_url}",
        f"spotify_url: {spotify_url}",
        f"blog_post_url: {blog_post_url}",
    ]
    if episode_metadata:
        for k, v in episode_metadata.items():
            context_parts.append(f"{k}: {v}")

    context_parts.append("\nquotes:")
    for i, q in enumerate(quotes, 1):
        context_parts.append(
            f"  {i}. speaker: {q.get('speaker', 'Unknown')}\n"
            f"     quote_text: {q.get('quote_text', q.get('text', ''))}\n"
            f"     context: {q.get('context', '')}"
        )

    user_message = "\n".join(context_parts) + "\n\nGenerate captions for all reels. Return ONLY valid JSON."
    want = {str(i) for i in range(1, len(quotes) + 1)}
    result: dict = {}
    # R1-10 (E18, 2026-10-23): one reply with a stray brace gave 0 caption files and the job said done. Now: the mend,
    # then up to _CAPTION_TRIES asks until every reel has its captions; what parsed in an earlier try is kept.
    for try_no in range(1, _CAPTION_TRIES + 1):
        response = run_ledger.create(
            client,
            step="seo_captions",
            prompt="seo_captions.md",
            attempt=try_no,
            model=_MODEL,
            max_tokens=16000,  # 5 reels × 3 platforms × 200+ words each ≈ 10-14k tokens
            system=system_prompt,
            messages=[{"role": "user", "content": user_message}],
        )
        raw = response.content[0].text
        try:
            got = _loads_lenient(raw, "seo_captions")
        except json.JSONDecodeError as exc:
            logger.error(
                "compose_seo_captions: non-JSON (try %d, len=%d stop=%s): %s at char %d",
                try_no,
                len(raw),
                getattr(response, "stop_reason", "?"),
                exc.msg,
                exc.pos,
            )
            continue
        if isinstance(got, dict):
            result.update(
                {
                    k: v
                    for k, v in got.items()
                    if k in want and isinstance(v, dict) and all(v.get(p) for p in ("instagram", "linkedin", "youtube"))
                }
            )
        if want <= set(result):
            break
        logger.warning("compose_seo_captions: try %d has captions for %s of %s", try_no, sorted(result), sorted(want))
    logger.info("compose_seo_captions: %d of %d reel entries", len(result), len(want))
    return result
