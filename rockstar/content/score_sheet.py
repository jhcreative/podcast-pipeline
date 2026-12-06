"""
score_sheet.py — R1-12: quotes.json's choice, as a page a person reads (John, 2026-10-25: "yes add scores.md").

Marcus scores every candidate for search (SEO), for answering a real question on its own (AEO), for being the line an
answer engine would quote and credit (GEO) and for stopping a scroll (ADR-0016). Those scores live in quotes.json, which
nobody reads as a page. Round 1 writes scores.md beside it: the picks and the ranked alternates in two tables, and what
a person must do before posting (listen, approve a long one). It is a view, rendered from quotes.json at upload time;
quotes.json stays the truth (PP-11), and a hand edit there wins the next time the sheet is written.

PURE module: stdlib only, no Drive or model calls, so the tests call it directly.
"""

from __future__ import annotations

_AXES = ("seo", "aeo", "geo", "stop")


def _cell(value) -> str:
    return " ".join(str(value if value is not None else "").split()).replace("|", "\\|")


def _row(q: dict, measured: bool) -> str:
    scores = q.get("scores") or {}
    cells = [q.get("id"), q.get("heading")]
    if measured:
        check = q.get("tape_check") or {}
        span = check.get("span_s")
        cells += [f"{span:.0f} s" if isinstance(span, (int, float)) else "", check.get("verdict", "")]
    cells += [q.get("answers")] + [scores.get(a, "") for a in _AXES]
    return "| " + " | ".join(_cell(c) for c in cells) + " |"


def render(data: dict, episode_code: str) -> str:
    """scores.md for one episode's quotes.json (its parsed dict)."""
    quotes = data.get("quotes") or []
    report = data.get("brand_team") or {}
    alternates = report.get("alternates") or []
    verbatim = report.get("verbatim") or {}
    lines = [
        f"# {episode_code} quote scores",
        "",
        "Each 1–5: **SEO** search, **AEO** answers a real question on its own, **GEO** the line an answer engine would "
        "quote and credit, **Stop** stops a scroll. Rendered from quotes.json, which stays the truth.",
        "",
        f"## The {len(quotes)} picks",
        "",
        "| # | Heading | Length | Check | Answers | SEO | AEO | GEO | Stop |",
        "|---|---|---|---|---|---|---|---|---|",
        *(_row(q, True) for q in quotes),
    ]
    if alternates:
        lines += [
            "",
            "## Alternates, best first",
            "",
            "| # | Heading | Answers | SEO | AEO | GEO | Stop |",
            "|---|---|---|---|---|---|---|",
            *(_row(q, False) for q in alternates),
        ]
    todo = [
        f"- **{x.get('id')}**: listen. {_cell('; '.join(x.get('reasons') or []))}" for x in verbatim.get("listen") or []
    ]
    todo += [
        f"- **{x.get('id')}**: long form ({x.get('span_s')} s), approve or drop it."
        for x in verbatim.get("long_form_pending") or []
    ]
    if todo:
        lines += ["", "## Before posting", "", *todo]
    return "\n".join(lines) + "\n"
