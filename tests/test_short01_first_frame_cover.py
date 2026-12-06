"""
test_short01_first_frame_cover.py — Phase 2 step 12a saves each reel's frame 0 as reel_NN_cover.jpg beside it.

The Shorts feed shows a frame YouTube picks, and its frame picker doesn't reliably offer frame 0, so John sets this
still by hand (2026-10-22). Each opener sits on its own speaker's background (REEL-08), so every reel gets its own
cover, made with the real ffmpeg from a real clip. A cover that can't be made or uploaded is an anomaly, never a failed
Phase 2; a reels-only run replaces only the covers of the reels it rendered, new one first, old one trashed after.
"""

import json
import os
import shutil
import subprocess
import sys
import tempfile
import types
from pathlib import Path

import _swap  # noqa: E402 — tests/: fakes go on the package too

REPO = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO))
TMP = Path(tempfile.mkdtemp(prefix="short01-"))
os.environ["RUN_LOG_PATH"] = str(TMP / "run_log.jsonl")

for _name in (
    "rockstar.clients.calendar_client",
    "rockstar.clients.drive_client",
    "rockstar.clients.gmail_client",
    "rockstar.clients.publisher_email",
    "rockstar.content.blog_publish",
    "rockstar.ops.workspace",
):
    _swap.put(_name, types.ModuleType(_name))
if "anthropic" not in sys.modules:
    _a = types.ModuleType("anthropic")
    _a.Anthropic = type("Anthropic", (), {"__init__": lambda self, *a, **k: None})
    _swap.put("anthropic", _a)

from rockstar.jobs import publish_finalize as pf  # noqa: E402
from rockstar.ops import run_ledger  # noqa: E402

pf._prepend_standup = lambda ep, text: None  # the stale-captions note of a per-quote run goes nowhere here

FFMPEG = os.environ.get("FFMPEG_BIN") or shutil.which("ffmpeg") or "/opt/homebrew/opt/ffmpeg-full/bin/ffmpeg"
os.environ["FFMPEG_BIN"] = FFMPEG


def _clip(path, color):
    """A real 1 s 1080x1920 clip whose first frame is one flat color."""
    subprocess.run(
        [
            FFMPEG,
            "-v",
            "error",
            "-y",
            "-f",
            "lavfi",
            "-i",
            f"color=c={color}:s=1080x1920:d=1:r=30",
            "-pix_fmt",
            "yuv420p",
            str(path),
        ],
        check=True,
    )
    return path


def _ledger(step_id, job_id):
    lines = (TMP / "run_log.jsonl").read_text().splitlines() if (TMP / "run_log.jsonl").exists() else []
    return [
        e
        for e in map(json.loads, lines)
        if e.get("event") == "step" and e.get("step") == step_id and e.get("job_id") == job_id
    ]


def _rgb(jpg):
    px = subprocess.run(
        [FFMPEG, "-v", "error", "-i", str(jpg), "-vf", "scale=1:1", "-f", "rawvideo", "-pix_fmt", "rgb24", "-"],
        capture_output=True,
        check=True,
    ).stdout
    return tuple(px[:3])


class _Drive:
    """A fake reels/ folder: list, upload (creates, as the real one does), trash; uploading the file named `fail`
    raises, as a Drive 503 would."""

    def __init__(self, files, fail=False):
        self.files, self.fail, self.trashed, self.uploaded = list(files), fail, [], []
        mod = sys.modules["rockstar.clients.drive_client"]
        mod.list_folder = lambda fid: list(self.files) if fid == "reels-folder" else []
        mod.trash_file = self.trashed.append
        mod.upload_file = self.upload

    def upload(self, path, folder_id, name, mime):
        if name == self.fail:
            raise RuntimeError("Drive 503")
        new = {"id": f"new-{len(self.uploaded)}", "name": name}
        self.uploaded.append((name, mime))
        self.files.append(new)
        return new


def _fake_google():
    disc = types.ModuleType("googleapiclient.discovery")
    files_api = types.SimpleNamespace(delete=lambda fileId: types.SimpleNamespace(execute=lambda: None))
    disc.build = lambda *a, **k: types.SimpleNamespace(files=lambda: files_api)
    _swap.put("googleapiclient", types.ModuleType("googleapiclient"))
    _swap.put("googleapiclient.discovery", disc)
    auth = types.ModuleType("google_auth")
    auth.drive_credentials = lambda: None
    _swap.put("rockstar.clients.google_auth", auth)


def _step12(job_id, reels, d, only_quotes=None):
    folder = [{"id": "reels-folder", "name": "reels", "mimeType": "application/vnd.google-apps.folder"}]
    quotes = [{"id": q, "index": int(q[1:])} for q in (only_quotes or [])]
    run_ledger.bind(job_id=job_id, episode="E99", run_kind="eval")
    run_ledger.begin("publish_finalize")
    try:
        pf._caption_and_upload_reels(
            apple_url="",
            blog_post_url="",
            episode_code="E99",
            episode_folder_id="F99",
            episode_metadata={},
            episode_title="T",
            folder_files=folder,
            only_quotes=only_quotes,
            quotes=quotes,
            quotes_with_words=[],
            reel_mp4s=reels,
            reels_dir=d,
            reels_only=True,
            spotify_url="",
        )
    finally:
        run_ledger.end()


def test_each_reel_gets_its_own_frame_zero():
    d = Path(tempfile.mkdtemp(dir=TMP))
    host = pf._first_frame_cover(_clip(d / "reel_01_host-line.mp4", "red"))
    guest = pf._first_frame_cover(_clip(d / "reel_02_guest-line.mp4", "blue"))
    assert (host.name, guest.name) == ("reel_01_cover.jpg", "reel_02_cover.jpg"), (host, guest)
    r, g, b = _rgb(host)
    assert r > 200 and g < 60 and b < 60, (r, g, b)  # reel_01's own red
    r, g, b = _rgb(guest)
    assert b > 200 and r < 60, (r, g, b)  # reel_02's own blue: one reel's opener is not another's (REEL-08)


def test_a_cover_that_cannot_be_made_is_an_anomaly_not_a_failure():
    d = Path(tempfile.mkdtemp(dir=TMP))
    (d / "reel_01_a.mp4").write_text("not a video")
    run_ledger.bind(job_id=901, episode="E99", run_kind="eval")
    run_ledger.begin("publish_finalize")
    try:
        run_ledger.step("12a", "first_frame_covers")
        assert pf._first_frame_cover(d / "reel_01_a.mp4") is None
    finally:
        run_ledger.end()
    got = _ledger("12a", 901)
    assert got and (got[-1]["outcome"], got[-1]["detail"]) == ("anomaly", "first-frame cover not made"), got


def test_a_per_quote_run_replaces_only_its_reels_cover():
    d = Path(tempfile.mkdtemp(dir=TMP))
    reel = _clip(d / "reel_03_c.mp4", "red")  # only q03 was re-rendered; reel_01's cover stays as it is
    _fake_google()
    drive = _Drive(
        [
            {"id": "c01", "name": "reel_01_cover.jpg"},
            {"id": "c03", "name": "reel_03_cover.jpg"},
            {"id": "r03", "name": "reel_03_c.mp4"},
            {"id": "m03", "name": "reel_03_captions.md"},
        ]
    )
    _step12(902, [reel], d, only_quotes=["q03"])
    assert drive.trashed == ["c03"], drive.trashed  # the replaced cover only, after its new one is up
    assert drive.uploaded == [("reel_03_c.mp4", "video/mp4"), ("reel_03_cover.jpg", "image/jpeg")], drive.uploaded


def test_a_drive_error_on_a_cover_keeps_its_old_cover_and_the_next_still_goes_up():
    d = Path(tempfile.mkdtemp(dir=TMP))
    reels = [_clip(d / "reel_01_a.mp4", "red"), _clip(d / "reel_02_b.mp4", "blue")]
    _fake_google()
    drive = _Drive(
        [{"id": "c01", "name": "reel_01_cover.jpg"}, {"id": "c02", "name": "reel_02_cover.jpg"}],
        fail="reel_01_cover.jpg",
    )
    _step12(903, reels, d)  # returns: the reels are already up, so a cover never fails Phase 2
    assert drive.trashed == ["c02"], drive.trashed  # reel_01's upload failed, so its old cover stays
    assert ("reel_02_cover.jpg", "image/jpeg") in drive.uploaded, drive.uploaded
    got = _ledger("12a", 903)
    assert got and (got[-1]["outcome"], got[-1]["detail"]) == ("anomaly", "first-frame covers not uploaded"), got


if __name__ == "__main__":
    for name, fn in sorted(globals().items()):
        if name.startswith("test_") and callable(fn):
            fn()
            print("  ok ", name)
