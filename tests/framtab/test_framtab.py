#!/usr/bin/env python3
"""Headless tests for FramTab Desktop.

Run under a virtual X server, with the mock server already listening:

  python3 tests/framtab/mock_xtream.py 8765 &
  xvfb-run -a -s "-screen 0 1280x800x24" python3 tests/framtab/test_framtab.py [shots-dir]

1. Parser tests (no display needed).
2. UI walk-through: home -> M3U (link + file) -> Xtream bad login -> Xtream
   login -> live/movies switch, group filter, search -> record -> recordings.
   Screenshots of each page go to shots-dir (default ./framtab-shots).
"""
import importlib.util
import os
import subprocess
import sys
import tempfile
import time

HERE = os.path.dirname(os.path.abspath(__file__))
APP = os.path.join(HERE, "..", "..", "live-build", "config", "includes.chroot", "usr", "lib", "framtab", "framtab.py")
SHOTS = os.path.abspath(sys.argv[1] if len(sys.argv) > 1 else "framtab-shots")
BASE = "http://127.0.0.1:8765"

home = tempfile.mkdtemp(prefix="framtab-home-")
os.environ["HOME"] = home
os.environ["XDG_CONFIG_HOME"] = os.path.join(home, ".config")
os.environ.pop("XDG_VIDEOS_DIR", None)

spec = importlib.util.spec_from_file_location("framtab", APP)
ft = importlib.util.module_from_spec(spec)
spec.loader.exec_module(ft)
from gi.repository import GLib, Gtk  # noqa: E402

failures = []


def check(cond, what):
    print(("PASS " if cond else "FAIL ") + what, flush=True)
    if not cond:
        failures.append(what)


# ------------------------------------------------------------ parser tests
items = ft.parse_m3u(open(os.path.join(HERE, "sample.m3u"), encoding="utf-8").read())
check(len(items) == 5, "m3u: 5 entries parsed (got %d)" % len(items))
check(items[0] == {"name": "News One HD", "group": "News", "url": BASE + "/stream/news1.ts"}, "m3u: name/group/url of entry 1")
check(items[1]["name"] == "Sport Arena, Live","m3u: comma in title -> %r" % items[1]["name"])
check(items[2]["name"] == "Kids Fun" and items[2]["group"] == "Kids", "m3u: tvg-name fallback + #EXTGRP")
check(items[3]["name"] == "Movie Night" and items[3]["group"] == "Other", "m3u: no attrs, #EXTVLCOPT skipped")
check(items[4]["name"] == "bare-url.m3u8", "m3u: bare URL without #EXTINF")
check(ft.parse_m3u("﻿#EXTM3U\r\n#EXTINF:-1,A\r\nhttp://x/a\r\n")[0]["name"] == "A", "m3u: BOM + CRLF")
check(ft.normalize_server(" example.com:8080/ ") == "http://example.com:8080", "normalize_server adds scheme")
check(ft.safe_filename("a/b:c*?") == "abc", "safe_filename strips unsafe chars")
try:
    ft.load_m3u(os.path.join(HERE, "mock_xtream.py"))
    check(False, "load_m3u rejects non-playlist")
except RuntimeError:
    check(True, "load_m3u rejects non-playlist")


# ------------------------------------------------------------ UI walk-through
os.makedirs(SHOTS, exist_ok=True)


def shot(name):
    while Gtk.events_pending():
        Gtk.main_iteration()
    path = os.path.join(SHOTS, name + ".png")
    subprocess.run(["import", "-window", "root", path], check=False)
    print("SHOT", path, flush=True)


def pump(seconds):
    end = time.time() + seconds
    while time.time() < end:
        while Gtk.events_pending():
            Gtk.main_iteration()
        time.sleep(0.02)


def wait_for(cond, timeout=10):
    end = time.time() + timeout
    while time.time() < end:
        while Gtk.events_pending():
            Gtk.main_iteration()
        if cond():
            return True
        time.sleep(0.05)
    return False


def visible_rows(lb):
    return [r for r in lb.get_children() if r.get_child_visible() and r.get_mapped()]


def run_ui(app):
    win = app.get_active_window()
    win.resize(1180, 760)
    pump(1)
    check(win.stack.get_visible_child_name() == "home", "ui: starts on home page")
    shot("01-home")

    # M3U via HTTP link
    win.show_page("m3u")
    win.m_src.set_text(BASE + "/playlist.m3u")
    win.do_m3u()
    ok = wait_for(lambda: win.stack.get_visible_child_name() == "browser")
    check(ok and len(win.items) == 5, "ui: m3u link loads 5 channels")
    check(not win.kind.get_visible(), "ui: live/movies switch hidden for m3u")
    pump(0.5)
    shot("02-m3u-browser")

    # group filter + search
    groups = win.groups.get_children()
    news = [r for r in groups if getattr(r, "group", None) == "News"][0]
    win.groups.select_row(news)
    pump(0.3)
    check(len(visible_rows(win.filter_list)) == 1, "ui: group filter News -> 1 row")
    win.groups.select_row(groups[0])
    win.search.set_text("night")
    wait_for(lambda: len(visible_rows(win.filter_list)) == 1, 3)
    check(len(visible_rows(win.filter_list)) == 1, "ui: search 'night' -> 1 row")
    win.search.set_text("")
    pump(0.5)

    # M3U via local file and an error case
    win.show_page("m3u")
    win.m_src.set_text(os.path.join(HERE, "sample.m3u"))
    win.do_m3u()
    check(wait_for(lambda: "Loaded 5" in win.m_status.get_text()), "ui: m3u file path loads")
    win.m_src.set_text(BASE + "/missing.m3u")
    win.do_m3u()
    check(wait_for(lambda: "Could not load" in win.m_status.get_text()), "ui: m3u 404 shows error")
    pump(0.3)
    shot("03-m3u-error")

    # Xtream bad login
    win.show_page("xtream")
    win.x_server.set_text("127.0.0.1:8765")
    win.x_user.set_text("demo")
    win.x_pass.set_text("wrong")
    win.do_xtream()
    check(wait_for(lambda: "Login failed" in win.x_status.get_text()), "ui: xtream wrong password rejected")
    pump(0.3)
    shot("04-xtream-error")

    # Xtream good login
    win.x_pass.set_text("p@ss word")
    win.x_remember.set_active(True)
    win.do_xtream()
    ok = wait_for(lambda: win.stack.get_visible_child_name() == "browser" and win.xtream is not None)
    check(ok and len(win.items) == 4, "ui: xtream login loads 4 live channels")
    if win.items:
        check(win.items[0]["url"] == BASE + "/live/demo/p%40ss%20word/101.ts", "ui: live URL quoting -> " + win.items[0]["url"])
        check(win.items[3]["group"] == "Other", "ui: stream without category -> Other")
    check(win.kind.get_visible(), "ui: live/movies switch shown for xtream")
    cfg_path = ft.CONFIG_FILE
    check(os.path.exists(cfg_path) and (os.stat(cfg_path).st_mode & 0o777) == 0o600, "ui: config saved with mode 600")
    pump(0.5)
    shot("05-xtream-live")

    win.kind.set_active_id("movies")
    ok = wait_for(lambda: len(win.items) == 2)
    check(ok, "ui: movies list loads 2 items")
    if ok:
        check(win.items[0]["url"].endswith("/501.mkv") and win.items[1]["url"].endswith("/502.mp4"), "ui: movie container extensions")
    pump(0.5)
    shot("06-xtream-movies")

    # Play + record (stream URL 404s, so ffmpeg should exit and the UI recover)
    win.filter_list.select_row(win.filter_list.get_children()[0])
    win.play_selected()
    check(win.now.get_text().startswith(("Now playing", "mpv is not installed")), "ui: play -> " + win.now.get_text())
    if win.player:
        win.player.terminate()
    win.current = win.items[0]
    win.toggle_record()
    if ft.shutil.which("ffmpeg"):
        check(win.recorder is not None, "ui: recording started")
        check(wait_for(lambda: win.recorder is None, 15), "ui: failed recording resets the button")
        check(win.rec_btn.get_label() == "●  Record", "ui: record button label restored")

    # Resume card on home
    win.show_page("home")
    pump(0.5)
    check(len(win.resume_card_slot.get_children()) == 1, "ui: 'Continue watching' card shown")
    shot("07-home-resume")

    # Recordings page with a fake recording
    os.makedirs(ft.REC_DIR, exist_ok=True)
    with open(os.path.join(ft.REC_DIR, "World News 2026-12-05 10-00-00.ts"), "wb") as f:
        f.write(b"\0" * 1500000)
    win.show_page("recordings")
    pump(0.5)
    check(len(win.rec_list.get_children()) >= 1, "ui: recordings listed")
    shot("08-recordings")

    app.quit()


class TestApp(ft.App):
    def do_activate(self):
        ft.App.do_activate(self)
        GLib.idle_add(lambda: (run_ui(self), False)[1])


errors = []
orig_hook = sys.excepthook
sys.excepthook = lambda t, v, tb: (errors.append(v), orig_hook(t, v, tb))
TestApp().run(None)
check(not errors, "ui: no Python exceptions (%d)" % len(errors))
print("\n%d failure(s)" % len(failures))
sys.exit(1 if failures else 0)
