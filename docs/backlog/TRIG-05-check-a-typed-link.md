# TRIG-05 — A link typed on the reprocess command is checked like an email's

**Owner:** Roy · **Tests:** George · **Review:** Toby · **Security:** Orly · **PO:** Angela
**Priority:** Low · **Status:** **Proposed** (Angela, 2026-10-20)
**Created:** 2026-10-20 · **Raised by:** Toby, PR #84 re-review

## Why

Since PR #84 a link given to `reprocess_episode` wins over the schedule's real one. The email path checks its links
(`publisher_email.episode_url_problems`: hosts, the pinned Apple show id, no id another episode holds); a typed one
isn't checked. A typo would replace a real link on the blog draft, the captions and the thank-you.

## Acceptance criteria

1. `reprocess_episode` runs each given link through `episode_url_problems`; a problem stops the tool (exit 2) with the
   reason. `--force-links` is the explicit override.
2. **Tests:** a wrong host, a foreign Apple show id and another episode's id are refused; a good pair queues.
3. **Local gate green.**
