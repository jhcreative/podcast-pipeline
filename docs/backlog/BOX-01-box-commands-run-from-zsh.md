# BOX-01 — A box command handed to John runs from his zsh as written

**Owner:** Oliver · **Tests:** George · **Review:** Toby · **Security:** Orly · **PO:** Angela
**Priority:** Medium: no harm done, but every hand-over line failed once before it ran · **Status:** **Proposed** (Angela, 2026-10-19)
**Created:** 2026-10-19 · **Raised by:** the team, during E35

## Why

John runs box commands himself, from Claude Code's `!`, which is zsh. During E35 two hand-over lines failed:

1. `source scripts/box.sh` from zsh: `box.sh` finds its folder with `${BASH_SOURCE[0]}`, which zsh leaves empty, so
   `dirname` gave `.` and it looked for `~/RockstarPodcast/box.conf`. It printed "box.conf is missing — cp
   scripts/box.conf.example scripts/box.conf", advice that would have had John overwrite a working config.
2. `rerun_brand_team` over ssh as `deploy`: refused. On the OVH box `.env` is `rockstar`'s alone (600), so a tool
   must run as `sudo -n -u rockstar` from `/opt/rockstar-pipeline` with `.env` loaded, as `freeze-episode.sh:36`
   already does. The tool's own docstring still says "Run on the server: cd /opt/rockstar-pipeline …", from the
   root-login Hetzner days.

The line that worked:

```
cd ~/jhc/curation/rockstar-podcast && bash -c 'source scripts/box.sh && ssh "$SERVER" "sudo -n -u rockstar bash -c \"cd /opt/rockstar-pipeline && set -a && . ./.env && set +a && venv/bin/python -m rockstar.tools.rerun_brand_team --episode 35\""'
```

Nobody should have to write that by hand.

## Acceptance criteria

1. **`scripts/box-run.sh <module> [args…]`** runs `venv/bin/python -m rockstar.tools.<module> args…` on the box in
   service, as `rockstar`, from the app dir, with `.env` loaded; it's a bash script with a shebang, so it runs the
   same from zsh, bash or `!`. Arguments cross ssh quoted (`printf %q`), never pasted into a string; the module name
   must match `^[a-z_]+$`.
2. **`box.sh` sourced from a shell that isn't bash** stops with one line: "box.sh needs bash: run the script, or
   wrap it in bash -c", not the missing-file advice. The missing-file message names the path it looked for.
3. **Docstrings** of every `rockstar/tools/*` module that says "Run on the server" show the `box-run.sh` line instead.
   The alerts that print a re-run command (`round_1._prepend_standup`, R1-08's alert) print the `box-run.sh` form.
4. **`box-run.sh --journal [minutes]`** prints the last N minutes of `rockstar-worker` (sudo journalctl, `-o cat`),
   free memory and the top five processes by RSS: the watch line the team asked John to paste.
5. **Tests:** `box-run.sh` against the fake box (`BOX_SERVER_OVERRIDE`, as the card rehearsal does) with an argument
   holding a space and a quote arrives intact; a bad module name exits 2 before ssh; `zsh -c 'source scripts/box.sh'`
   prints the bash line.
6. **Local gate green** (`scripts/check.sh`, shellcheck included).

## Open questions

| # | Question | Angela's recommendation | Answer |
|---|---|---|---|
| Q1 | Should `box-run.sh` refuse tools that write (rerun, reprocess) without a `--yes`? | No: John typing the line is the yes (OPS-5); a second prompt trains clicking through. | |
