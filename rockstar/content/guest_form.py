"""
guest_form.py — BIO-01: the guest's own name, email and bio from the "Podcast Guest Info" form.

WHY: until 2026-10-01 nothing read the form. The guest name was "TBD" after Round 1, and the bio was whatever the
model wrote from the host's spoken intro (E32), or a placeholder someone pasted over by hand. Every guest from
here on fills in the form; this module makes that the source.

WHERE THE ANSWERS LIVE: the form's linked Sheet, "Podcast Guest Info (Responses)", tab gid 815049215 (John's
working view, 2026-10-01). It is read as a CSV export of THAT tab through the pipeline's existing Drive
delegation (google_auth.drive_credentials, full Drive scope). No Sheets API, no new scope, no new dependency.
The Sheets API is not enabled on the pipeline's project, and doesn't need to be.

HOW A GUEST IS MATCHED: the episode's guest is the form respondent whose name the HOST SAYS in the first minutes
of the recording ("…to our guest, Imogen Farrelly…"). A row matches when its full name (normalized: case,
punctuation, honorifics such as "Dr.") appears in the normalized intro text. Several rows for the same person
(re-submissions) collapse to the newest. Exactly one person must match:
  - one     → {"name", "email", "bio", "website", "timestamp"}
  - none    → None, reason "no form answer names a guest heard in the intro"
  - several → None, reason "N form answers match the intro: <names>" (two guests, or a name said in passing)
BIO-02 (E6, 2026-10-01): speech-to-text mishears surnames. Avery's form says "Avery Kestrelmore MD"; the
transcript says "dr avery kestral more md". So a row also matches when its FIRST name is heard exactly and its
SURNAME is at least SURNAME_SIMILARITY alike (difflib ratio, spaces ignored) to the words that follow that first
name in the intro: "kestrelmore" vs "kestralmore" = 0.91. The exactly-one-person rule still decides. No
first-name-only match, and a miss falls back to the prompt's documented path and is logged and written to the
schedule notes.

PRIVACY: answers are personal data. This module returns the matched row to the caller and NEVER logs answer
text: only counts, the row's timestamp and the match rule. test_r1_reliability.py pins that with a sentinel.
"""

from __future__ import annotations

import csv
import difflib
import io
import logging
import re
import unicodedata

from rockstar.gates.host_identity import CO_HOSTS, is_host

logger = logging.getLogger(__name__)

SHEET_ID = "SHEET_ID_EXAMPLE"
SHEET_GID = "815049215"
INTRO_SECONDS = 300
SURNAME_SIMILARITY = 0.85  # the host names the guest in the opening; 5 minutes is generous and keeps chatter out

# Header → field. Matched on normalized header text (the Sheet's own headers carry stray spaces:
# " Your name ", "Bio/Introduction "). A header that is missing is an error, not a silent empty field.
_COLUMNS = {
    "name": ("your name",),
    "bio": ("bio/introduction", "bio / introduction", "bio"),
    "email": ("email address",),
    "timestamp": ("timestamp",),
    "website": ("your primary website",),
}
_HONORIFICS = {"dr", "doctor", "mr", "mrs", "ms", "miss", "prof", "professor", "rev", "phd", "md", "nd"}


def _norm(s: str) -> str:
    s = unicodedata.normalize("NFKD", s or "").encode("ascii", "ignore").decode()
    s = re.sub(r"[^a-z0-9 ]+", " ", s.lower())
    return re.sub(r"\s+", " ", s).strip()


def _name_key(name: str) -> str:
    return " ".join(w for w in _norm(name).split() if w not in _HONORIFICS)


def fetch_rows() -> list[dict]:
    """Download the responses tab and return one dict per answer, with the _COLUMNS fields. Raises on failure."""
    from google.auth.transport.requests import AuthorizedSession

    from rockstar.clients import google_auth

    session = AuthorizedSession(google_auth.drive_credentials())
    r = session.get(
        f"https://docs.google.com/spreadsheets/d/{SHEET_ID}/export",
        params={"format": "csv", "gid": SHEET_GID},
        timeout=30,
    )
    if r.status_code != 200 or "text/csv" not in r.headers.get("content-type", ""):
        raise RuntimeError(f"guest form export failed: HTTP {r.status_code} {r.headers.get('content-type')}")
    return parse_csv(r.content.decode("utf-8"))


def parse_csv(text: str) -> list[dict]:
    rows = list(csv.reader(io.StringIO(text)))
    if not rows:
        raise RuntimeError("guest form export is empty")
    header = [_norm(h).replace(" / ", "/") for h in rows[0]]
    raw_header = [re.sub(r"\s+", " ", h.strip().lower()) for h in rows[0]]
    idx = {}
    for field, names in _COLUMNS.items():
        hit = next((i for i, h in enumerate(raw_header) if h in names), None)
        if hit is None:
            hit = next((i for i, h in enumerate(header) if h in {_norm(n) for n in names}), None)
        if hit is None and field in ("name", "bio"):
            raise RuntimeError(f"guest form has no '{names[0]}' column (headers changed?)")
        idx[field] = hit
    out = []
    for row in rows[1:]:
        rec = {f: (row[i].strip() if i is not None and i < len(row) else "") for f, i in idx.items()}
        if rec["name"]:
            out.append(rec)
    return out


def _heard(key: str, intro_words: list[str]) -> str | None:
    """'exact' if the full name is in the intro, 'similar' if the first name is heard and the surname is
    SURNAME_SIMILARITY-alike to the 1–3 words after it, else None."""
    if f" {key} " in f" {' '.join(intro_words)} ":
        return "exact"
    first, rest = key.split()[0], "".join(key.split()[1:])
    for i, w in enumerate(intro_words):
        if w != first:
            continue
        for n in (1, 2, 3):
            cand = "".join(w2 for w2 in intro_words[i + 1 : i + 1 + n] if w2 not in _HONORIFICS)
            if cand and difflib.SequenceMatcher(None, rest, cand).ratio() >= SURNAME_SIMILARITY:
                return "similar"
    return None


_HOST_FIRST = "heather"  # said in every intro: never a first-name-only match (some guests are Heathers too, REEL-08)
# First names that are also everyday words: heard by chance, so never matched on a first name alone.
_WORD_NAMES = {
    "may",
    "may",
    "june",
    "joy",
    "hope",
    "faith",
    "grace",
    "will",
    "mark",
    "rose",
    "summer",
    "dawn",
    "eve",
    "autumn",
    "ivy",
    "iris",
    "jean",
    "pat",
    "bill",
    "art",
    "sky",
    "star",
    "honey",
    "ruby",
    "amber",
    "olive",
    "pearl",
    "holly",
    "angel",
    "sunny",
    "rich",
    "miles",
    "chase",
    "drew",
    "page",
    "lane",
}


def match_guest(rows: list[dict], intro_text: str, used: set[str] | None = None) -> tuple[dict | None, str]:
    """Return (row, rule) for exactly one person named in the intro, else (None, reason)."""
    intro_words = _norm(intro_text).split()
    people: dict[str, dict] = {}
    rules: dict[str, str] = {}
    for rec in rows:
        key = _name_key(rec["name"])
        if len(key.split()) < 2:
            continue  # a single-word name can't be matched safely against free speech
        how = _heard(key, intro_words)
        if how:
            rules[key] = how
            prev = people.get(key)
            if prev is None or rec.get("timestamp", "") >= prev.get("timestamp", ""):
                people[key] = rec
    if len(people) == 1:
        key, rec = next(iter(people.items()))
        return rec, (
            "full name heard in the intro"
            if rules[key] == "exact"
            else "first name heard, surname spelled differently in the transcript (form spelling used)"
        )
    if not people:
        # A first name heard in the intro that belongs to exactly ONE person in the form is that person; two people
        # sharing it stay unmatched (the caller records which rule matched). An answer another episode already used is
        # never a first-name candidate: "my husband Mike" mustn't pull in a past Mike.
        # log: docs/carry-forward/2026-10-13-remodel.md#guest-match
        used = used or set()
        by_first: dict[str, dict[str, dict]] = {}
        for rec in rows:
            key = _name_key(rec["name"])
            if len(key.split()) < 2 or key in used or (rec.get("email") or "").strip().lower() in used:
                continue
            prev = by_first.setdefault(key.split()[0], {}).get(key)
            if prev is None or rec.get("timestamp", "") >= prev.get("timestamp", ""):
                by_first[key.split()[0]][key] = rec
        counts = {w: intro_words.count(w) for w in set(intro_words)}
        unique = [
            (first, next(iter(people_.values())))
            for first, people_ in by_first.items()
            if counts.get(first, 0) >= 2 and len(people_) == 1 and first != _HOST_FIRST and first not in _WORD_NAMES
        ]
        if len(unique) == 1:
            return unique[0][
                1
            ], "first name heard in the intro, the only form answer with that first name (surname not heard)"
        if len(unique) > 1:
            return None, f"{len(unique)} form answers' first names are heard in the intro: no single guest"
        return None, "no form answer names a guest heard in the intro"
    return None, f"{len(people)} form answers match the intro: {', '.join(sorted(r['name'] for r in people.values()))}"


def intro_text_from_segments(segments: list[dict], seconds: int = INTRO_SECONDS) -> str:
    return " ".join((s.get("text") or "") for s in segments if float(s.get("start") or 0) < seconds)


def used_by_other_episodes(schedule: dict, episode_code: str) -> set[str]:
    """Guest name keys and emails already on another episode's schedule entry (Toby's condition 2)."""
    out: set[str] = set()
    for e in schedule.get("episodes", []):
        if str(e.get("episode_code")) == episode_code:
            continue
        if e.get("guest_name"):
            out.add(_name_key(str(e["guest_name"])))
        if e.get("guest_email"):
            out.add(str(e["guest_email"]).strip().lower())
    return out


_NOT_A_GUEST = {"guest", "tbd", "tba", "unknown"}  # placeholder words a hand edit might leave in guest_name


def known_guest(entry: dict | None) -> tuple[str, str] | None:
    """A re-run's guest as its schedule entry already names her: (name, email), or None when the entry names no one
    the intro could be trusted over: no entry, the host, the co-host, a pair ("Heather & John"), a one-word name or a
    placeholder ("Special Guest", "Guest TBD")."""
    name = str((entry or {}).get("guest_name") or "").strip()
    key = _name_key(name)
    words = key.split()
    if len(words) < 2 or is_host(name) or key in CO_HOSTS or "&" in name or "and" in words:
        return None
    if _NOT_A_GUEST & set(words):
        return None
    return name, str((entry or {}).get("guest_email") or "").strip()


def lookup(
    segments: list[dict], used: set[str] | None = None, known: tuple[str, str] | None = None
) -> tuple[dict | None, str]:
    """Round 1 entry point. Never raises: a form outage is a logged miss, not a failed episode.

    `known` is a re-run's guest from its schedule entry (known_guest). She wins over the intro: E25's intro names
    Bryony's colleague "Angela Marchetti" in full, the full-name rule matched Angela, and the guest gate then refused five
    quotes of Bryony's as "all the host" (job 198, 2026-10-22). The form still supplies her email and bio when it has her.
    """
    if known:
        name, email = known
        # The rule's text before any colon is what the ledger records (round_1), so each outcome has its own.
        try:
            rows = fetch_rows()
        except Exception as exc:  # noqa: BLE001 — the schedule's name stands; only the bio is missing
            logger.warning("guest_form: lookup unavailable (%s): %s", type(exc).__name__, exc)
            return {"name": name, "email": email, "bio": ""}, "re-run guest, form unavailable (no bio)"
        key = _name_key(name)
        mine = [r for r in rows if _name_key(r["name"]) == key]
        if mine:
            rec = max(mine, key=lambda r: r.get("timestamp", ""))
            return {**rec, "email": rec.get("email") or email}, "re-run guest, found in the form"
        return {"name": name, "email": email, "bio": ""}, "re-run guest, not in the form (no bio)"
    try:
        rows = fetch_rows()
    except Exception as exc:  # noqa: BLE001 — degrade to the documented no-bio path
        logger.warning("guest_form: lookup unavailable (%s): %s", type(exc).__name__, exc)
        return None, f"form unavailable ({type(exc).__name__})"
    rec, rule = match_guest(rows, intro_text_from_segments(segments), used)
    if rec:
        logger.info(
            "guest_form: matched 1 of %d answers (%s; submitted %s)", len(rows), rule, rec.get("timestamp", "?")
        )
    else:
        logger.info(
            "guest_form: no match among %d answers (%s)",
            len(rows),
            rule if "match the intro" not in rule else rule.split(":")[0],
        )
    return rec, rule
