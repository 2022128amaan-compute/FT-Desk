#!/usr/bin/env python3
"""FramTab Desktop - IPTV player for FT Desk.

Xtream Codes login or M3U playlist -> categories -> channels/movies.
Playback with mpv, recording with ffmpeg into ~/Videos/FramTab.
"""
import json
import os
import re
import shutil
import signal
import subprocess
import threading
import time
import urllib.parse
import urllib.request

import gi

gi.require_version("Gtk", "3.0")
gi.require_version("Gdk", "3.0")
gi.require_version("GdkPixbuf", "2.0")
from gi.repository import Gdk, GdkPixbuf, GLib, Gtk, Pango  # noqa: E402

APP_NAME = "FramTab"
VERSION = "1.0.0"
HERE = os.path.dirname(os.path.abspath(__file__))
LOGO = os.path.join(HERE, "framtab-logo.png")
CONFIG_DIR = os.path.join(GLib.get_user_config_dir(), "framtab")
CONFIG_FILE = os.path.join(CONFIG_DIR, "config.json")
REC_DIR = os.path.join(
    GLib.get_user_special_dir(GLib.UserDirectory.DIRECTORY_VIDEOS) or os.path.expanduser("~/Videos"),
    "FramTab",
)
UA = "FramTab-Desktop/" + VERSION

CSS = b"""
window, .ft-bg { background-image: linear-gradient(180deg, #05090C 0%, #080F17 100%); color: #FFFFFF; }
.ft-tagline { color: #FFFFFF; letter-spacing: 4px; font-size: 11pt; }
.ft-sub { color: #91969A; font-size: 15pt; }
.ft-muted { color: #91969A; }
.ft-title { font-size: 20pt; font-weight: 800; }
.ft-card { background-color: #101519; border-radius: 18px; padding: 18px 22px; border: 1px solid #161C21; }
.ft-card:hover { background-color: #141A1F; border-color: #19C95A; }
.ft-card-title { font-size: 17pt; font-weight: 700; color: #FFFFFF; }
.ft-card-sub { font-size: 12pt; color: #91969A; }
.ft-icon { background-color: #19C95A; border-radius: 16px; color: #04120A; min-width: 64px; min-height: 64px; }
button.ft-primary { background-image: none; background-color: #19C95A; color: #04120A; border: none;
  border-radius: 12px; padding: 10px 22px; font-weight: 800; box-shadow: none; text-shadow: none; }
button.ft-primary:hover { background-color: #2BDB6C; }
button.ft-flat { background-image: none; background-color: transparent; color: #FFFFFF; border: none; box-shadow: none; }
button.ft-flat:hover { color: #19C95A; }
button.ft-rec { background-image: none; background-color: #101519; color: #FFFFFF; border: 1px solid #2A3138; border-radius: 12px; }
button.ft-rec.active { background-color: #E5484D; color: #FFFFFF; border-color: #E5484D; }
entry { background-color: #101519; color: #FFFFFF; border: 1px solid #232A31; border-radius: 12px; padding: 10px 12px; caret-color: #19C95A; }
entry:focus { border-color: #19C95A; }
list, listbox, .ft-list { background-color: transparent; color: #FFFFFF; }
list row, listbox row { padding: 10px 14px; border-radius: 10px; }
list row:hover, listbox row:hover { background-color: #141A1F; }
list row:selected, listbox row:selected { background-color: #19C95A; color: #04120A; }
list row:selected label, listbox row:selected label { color: #04120A; }
.ft-sidebar { background-color: #070D13; border-right: 1px solid #12181D; }
.ft-header { background-color: #070D13; border-bottom: 1px solid #12181D; padding: 8px 14px; }
.ft-brand { color: #00C43B; font-weight: 900; font-size: 16pt; }
.ft-error { color: #FF6B6B; }
.ft-ok { color: #19C95A; }
scrollbar slider { background-color: #2A3138; border-radius: 8px; min-width: 6px; }
notebook header, notebook tab { background: transparent; border: none; }
combobox button, button.combo { background-image: none; background-color: #101519; color: #FFFFFF;
  border: 1px solid #232A31; border-radius: 12px; box-shadow: none; text-shadow: none; padding: 8px 12px; }
combobox button:hover { border-color: #19C95A; }
menu, .menu, combobox window menu { background-color: #101519; color: #FFFFFF; }
menu menuitem:hover { background-color: #19C95A; color: #04120A; }
check { background-image: none; background-color: #101519; border: 1px solid #2A3138; color: #04120A; }
check:checked { background-color: #19C95A; border-color: #19C95A; }
checkbutton label { color: #FFFFFF; }
paned > separator { background-image: none; background-color: #12181D; min-width: 1px; }
"""


# ---------------------------------------------------------------- data helpers
def load_config():
    try:
        with open(CONFIG_FILE) as f:
            return json.load(f)
    except Exception:
        return {}


def save_config(cfg):
    os.makedirs(CONFIG_DIR, exist_ok=True)
    tmp = CONFIG_FILE + ".tmp"
    with open(tmp, "w") as f:
        json.dump(cfg, f, indent=2)
    os.chmod(tmp, 0o600)
    os.replace(tmp, CONFIG_FILE)


def http_get(url, timeout=30):
    req = urllib.request.Request(url, headers={"User-Agent": UA})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return r.read()


def normalize_server(server):
    server = server.strip().rstrip("/")
    if server and not re.match(r"^https?://", server, re.I):
        server = "http://" + server
    return server


class Xtream:
    def __init__(self, server, username, password):
        self.server = normalize_server(server)
        self.username = username.strip()
        self.password = password

    def api(self, action=None, **params):
        q = {"username": self.username, "password": self.password}
        if action:
            q["action"] = action
        q.update(params)
        url = self.server + "/player_api.php?" + urllib.parse.urlencode(q)
        return json.loads(http_get(url).decode("utf-8", "replace") or "null")

    def login(self):
        info = self.api()
        if not isinstance(info, dict) or str(info.get("user_info", {}).get("auth")) != "1":
            raise RuntimeError("Login failed: check server URL, username and password.")
        return info

    def _q(self, s):
        return urllib.parse.quote(str(s), safe="")

    def live(self):
        cats = {str(c.get("category_id")): c.get("category_name", "Other") for c in (self.api("get_live_categories") or [])}
        items = []
        for s in self.api("get_live_streams") or []:
            items.append({
                "name": s.get("name") or "Channel",
                "group": cats.get(str(s.get("category_id")), "Other"),
                "url": "%s/live/%s/%s/%s.ts" % (self.server, self._q(self.username), self._q(self.password), s.get("stream_id")),
            })
        return items

    def movies(self):
        cats = {str(c.get("category_id")): c.get("category_name", "Other") for c in (self.api("get_vod_categories") or [])}
        items = []
        for s in self.api("get_vod_streams") or []:
            ext = s.get("container_extension") or "mp4"
            items.append({
                "name": s.get("name") or "Movie",
                "group": cats.get(str(s.get("category_id")), "Other"),
                "url": "%s/movie/%s/%s/%s.%s" % (self.server, self._q(self.username), self._q(self.password), s.get("stream_id"), ext),
            })
        return items


EXTINF_ATTR = re.compile(r'([\w-]+)="([^"]*)"')


URL_LINE = re.compile(r"^([a-z][a-z0-9+.-]*://|/|~/)", re.I)


def parse_m3u(text):
    items, cur = [], None
    for raw in text.lstrip("﻿").splitlines():
        line = raw.strip()
        if not line:
            continue
        if line.upper().startswith("#EXTINF"):
            attrs = dict(EXTINF_ATTR.findall(line))
            # Title = everything after the first comma outside the quoted
            # attributes (titles may contain commas, attributes may too).
            rest = EXTINF_ATTR.sub("", line)
            name = rest.split(",", 1)[1].strip() if "," in rest else ""
            cur = {"name": name or attrs.get("tvg-name") or "Channel", "group": attrs.get("group-title") or "Other"}
        elif line.upper().startswith("#EXTGRP:") and cur is not None:
            cur["group"] = line.split(":", 1)[1].strip() or cur["group"]
        elif line.startswith("#") or not URL_LINE.match(line):
            continue
        else:
            item = cur or {"name": os.path.basename(line) or line, "group": "Other"}
            item["url"] = line
            items.append(item)
            cur = None
    return items


def load_m3u(source):
    source = source.strip()
    if os.path.isfile(os.path.expanduser(source)):
        with open(os.path.expanduser(source), "rb") as f:
            data = f.read()
    else:
        data = http_get(source, timeout=60)
    items = parse_m3u(data.decode("utf-8", "replace"))
    if not items:
        raise RuntimeError("No channels found in that playlist.")
    return items


def safe_filename(name):
    return re.sub(r"[^A-Za-z0-9 ._-]+", "", name).strip()[:60] or "recording"


# ---------------------------------------------------------------- UI helpers
def label(text, css=None, xalign=0.0, wrap=False):
    lb = Gtk.Label(label=text, xalign=xalign)
    if wrap:
        lb.set_line_wrap(True)
    if css:
        for c in css.split():
            lb.get_style_context().add_class(c)
    return lb


def add_class(w, *classes):
    for c in classes:
        w.get_style_context().add_class(c)
    return w


def icon_tile(icon_name):
    box = add_class(Gtk.Box(), "ft-icon")
    box.set_size_request(64, 64)
    img = Gtk.Image.new_from_icon_name(icon_name, Gtk.IconSize.DIALOG)
    img.set_pixel_size(30)
    box.set_center_widget(img)
    box.set_valign(Gtk.Align.CENTER)
    return box


def card(icon_name, title, subtitle, on_click):
    btn = Gtk.Button()
    btn.set_relief(Gtk.ReliefStyle.NONE)
    add_class(btn, "ft-card")
    row = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=22)
    row.pack_start(icon_tile(icon_name), False, False, 0)
    txt = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=2)
    txt.set_valign(Gtk.Align.CENTER)
    txt.pack_start(label(title, "ft-card-title"), False, False, 0)
    txt.pack_start(label(subtitle, "ft-card-sub"), False, False, 0)
    row.pack_start(txt, True, True, 0)
    btn.add(row)
    btn.connect("clicked", lambda *_: on_click())
    return btn


def logo_widget(height=70):
    if os.path.exists(LOGO):
        try:
            pb = GdkPixbuf.Pixbuf.new_from_file_at_scale(LOGO, -1, height, True)
            return Gtk.Image.new_from_pixbuf(pb)
        except GLib.Error:
            pass
    return label("FRAMTAB", "ft-brand", xalign=0.5)


# ---------------------------------------------------------------- main window
class FramTab(Gtk.ApplicationWindow):
    def __init__(self, app):
        super().__init__(application=app, title=APP_NAME)
        self.set_default_size(1180, 760)
        self.set_icon_name("framtab")
        add_class(self, "ft-bg")
        self.cfg = load_config()
        self.items = []
        self.source_label = ""
        self.player = None
        self.recorder = None
        self.rec_file = None

        self.stack = Gtk.Stack()
        self.stack.set_transition_type(Gtk.StackTransitionType.CROSSFADE)
        self.stack.add_named(self.build_home(), "home")
        self.stack.add_named(self.build_xtream(), "xtream")
        self.stack.add_named(self.build_m3u(), "m3u")
        self.stack.add_named(self.build_browser(), "browser")
        self.stack.add_named(self.build_recordings(), "recordings")
        self.add(self.stack)
        self.connect("delete-event", self.on_close)
        self.show_all()
        self.show_page("home")

    # -------------------------------------------------- pages
    def page_box(self):
        outer = Gtk.Box(orientation=Gtk.Orientation.VERTICAL)
        outer.set_halign(Gtk.Align.CENTER)
        outer.set_size_request(720, -1)
        return outer

    def back_button(self, target="home"):
        b = add_class(Gtk.Button(label="←  Back"), "ft-flat")
        b.set_halign(Gtk.Align.START)
        b.connect("clicked", lambda *_: self.show_page(target))
        return b

    def build_home(self):
        box = self.page_box()
        box.set_margin_top(60)
        logo = logo_widget(86)
        logo.set_halign(Gtk.Align.CENTER)
        box.pack_start(logo, False, False, 0)
        tl = label("ENTERTAINMENT, ANYTIME, ANYWHERE", "ft-tagline", 0.5)
        tl.set_margin_top(16)
        box.pack_start(tl, False, False, 0)
        sub = label("Choose how to start watching", "ft-sub", 0.5)
        sub.set_margin_top(10)
        sub.set_margin_bottom(46)
        box.pack_start(sub, False, False, 0)

        self.resume_card_slot = Gtk.Box(orientation=Gtk.Orientation.VERTICAL)
        box.pack_start(self.resume_card_slot, False, False, 0)
        box.pack_start(card("network-server-symbolic", "Login with Xtream Codes",
                            "Server URL, username & password", lambda: self.show_page("xtream")), False, False, 10)
        box.pack_start(card("list-add-symbolic", "Add M3U Playlist",
                            "Paste an .m3u / .m3u8 link or open a file", lambda: self.show_page("m3u")), False, False, 10)

        spacer = Gtk.Box()
        box.pack_start(spacer, True, True, 0)
        rec = add_class(Gtk.Button(), "ft-flat")
        rb = Gtk.Box(spacing=12)
        img = Gtk.Image.new_from_icon_name("media-playlist-repeat-symbolic", Gtk.IconSize.LARGE_TOOLBAR)
        rb.pack_start(img, False, False, 0)
        rb.pack_start(label("My Recordings", "ft-card-title"), False, False, 0)
        rec.add(rb)
        rec.set_halign(Gtk.Align.CENTER)
        rec.set_margin_bottom(28)
        rec.connect("clicked", lambda *_: self.show_page("recordings"))
        box.pack_end(rec, False, False, 0)
        return box

    def refresh_resume_card(self):
        for c in self.resume_card_slot.get_children():
            self.resume_card_slot.remove(c)
        last = self.cfg.get("last")
        if not last:
            return
        if last.get("type") == "xtream":
            sub = "%s @ %s" % (last.get("username", ""), urllib.parse.urlparse(last.get("server", "")).netloc or last.get("server", ""))
        else:
            sub = last.get("source", "")
            sub = sub if len(sub) < 60 else sub[:57] + "..."
        c = card("media-playback-start-symbolic", "Continue watching", sub, self.resume_last)
        self.resume_card_slot.pack_start(c, False, False, 10)
        self.resume_card_slot.show_all()

    def form_row(self, box, title, entry):
        box.pack_start(label(title, "ft-muted"), False, False, 4)
        box.pack_start(entry, False, False, 6)

    def build_xtream(self):
        box = self.page_box()
        box.set_margin_top(30)
        box.pack_start(self.back_button(), False, False, 0)
        box.pack_start(label("Login with Xtream Codes", "ft-title"), False, False, 18)
        last = self.cfg.get("xtream", {})
        self.x_server = Gtk.Entry(placeholder_text="http://server:port", text=last.get("server", ""))
        self.x_user = Gtk.Entry(placeholder_text="Username", text=last.get("username", ""))
        self.x_pass = Gtk.Entry(placeholder_text="Password", text=last.get("password", ""))
        self.x_pass.set_visibility(False)
        self.x_remember = Gtk.CheckButton(label="Remember this login on this computer")
        self.x_remember.set_active(bool(last))
        self.form_row(box, "Server URL", self.x_server)
        self.form_row(box, "Username", self.x_user)
        self.form_row(box, "Password", self.x_pass)
        box.pack_start(self.x_remember, False, False, 8)
        self.x_status = label("", "ft-muted", wrap=True)
        btn = add_class(Gtk.Button(label="Connect"), "ft-primary")
        btn.set_halign(Gtk.Align.START)
        btn.connect("clicked", lambda *_: self.do_xtream())
        self.x_pass.connect("activate", lambda *_: self.do_xtream())
        box.pack_start(btn, False, False, 14)
        box.pack_start(self.x_status, False, False, 6)
        return box

    def build_m3u(self):
        box = self.page_box()
        box.set_margin_top(30)
        box.pack_start(self.back_button(), False, False, 0)
        box.pack_start(label("Add M3U Playlist", "ft-title"), False, False, 18)
        self.m_src = Gtk.Entry(placeholder_text="https://example.com/playlist.m3u8", text=self.cfg.get("m3u", {}).get("source", ""))
        self.form_row(box, "Playlist link or file path", self.m_src)
        row = Gtk.Box(spacing=10)
        load = add_class(Gtk.Button(label="Load playlist"), "ft-primary")
        load.connect("clicked", lambda *_: self.do_m3u())
        self.m_src.connect("activate", lambda *_: self.do_m3u())
        pick = add_class(Gtk.Button(label="Open file…"), "ft-rec")
        pick.connect("clicked", self.pick_m3u_file)
        row.pack_start(load, False, False, 0)
        row.pack_start(pick, False, False, 0)
        box.pack_start(row, False, False, 14)
        self.m_status = label("", "ft-muted", wrap=True)
        box.pack_start(self.m_status, False, False, 6)
        return box

    def build_browser(self):
        root = Gtk.Box(orientation=Gtk.Orientation.VERTICAL)
        header = add_class(Gtk.Box(spacing=12), "ft-header")
        back = add_class(Gtk.Button(label="←"), "ft-flat")
        back.connect("clicked", lambda *_: self.show_page("home"))
        header.pack_start(back, False, False, 0)
        header.pack_start(logo_widget(30), False, False, 0)
        self.src_label = label("", "ft-muted")
        self.src_label.set_ellipsize(Pango.EllipsizeMode.END)
        header.pack_start(self.src_label, True, True, 0)
        self.kind = Gtk.ComboBoxText()
        self.kind.append("live", "Live TV")
        self.kind.append("movies", "Movies")
        self.kind.set_active_id("live")
        self.kind.connect("changed", lambda *_: self.load_kind())
        header.pack_start(self.kind, False, False, 0)
        self.search = Gtk.SearchEntry(placeholder_text="Search channels")
        self.search.set_size_request(280, -1)
        self.search.connect("search-changed", lambda *_: self.filter_list.invalidate_filter())
        header.pack_start(self.search, False, False, 0)
        root.pack_start(header, False, False, 0)

        body = Gtk.Paned(orientation=Gtk.Orientation.HORIZONTAL)
        side = add_class(Gtk.ScrolledWindow(), "ft-sidebar")
        side.set_size_request(260, -1)
        self.groups = Gtk.ListBox()
        self.groups.connect("row-selected", lambda *_: self.filter_list.invalidate_filter())
        side.add(self.groups)
        body.pack1(side, False, False)

        right = Gtk.Box(orientation=Gtk.Orientation.VERTICAL)
        sc = Gtk.ScrolledWindow()
        self.filter_list = Gtk.ListBox()
        self.filter_list.set_filter_func(self.row_visible)
        self.filter_list.connect("row-activated", lambda lb, row: self.play(row.item))
        sc.add(self.filter_list)
        right.pack_start(sc, True, True, 0)

        bar = add_class(Gtk.Box(spacing=10), "ft-header")
        self.now = label("Double-click a channel to play", "ft-muted")
        self.now.set_ellipsize(Pango.EllipsizeMode.END)
        bar.pack_start(self.now, True, True, 0)
        play = add_class(Gtk.Button(label="▶  Play"), "ft-primary")
        play.connect("clicked", lambda *_: self.play_selected())
        self.rec_btn = add_class(Gtk.Button(label="●  Record"), "ft-rec")
        self.rec_btn.connect("clicked", lambda *_: self.toggle_record())
        bar.pack_end(self.rec_btn, False, False, 0)
        bar.pack_end(play, False, False, 0)
        right.pack_start(bar, False, False, 0)
        body.pack2(right, True, False)
        root.pack_start(body, True, True, 0)
        return root

    def build_recordings(self):
        box = self.page_box()
        box.set_size_request(820, -1)
        box.set_margin_top(30)
        box.pack_start(self.back_button(), False, False, 0)
        box.pack_start(label("My Recordings", "ft-title"), False, False, 18)
        box.pack_start(label("Saved in " + REC_DIR, "ft-muted"), False, False, 4)
        sc = Gtk.ScrolledWindow()
        sc.set_size_request(-1, 460)
        self.rec_list = Gtk.ListBox()
        self.rec_list.connect("row-activated", lambda lb, row: self.open_path(row.path))
        sc.add(self.rec_list)
        box.pack_start(sc, True, True, 12)
        folder = add_class(Gtk.Button(label="Open folder"), "ft-rec")
        folder.set_halign(Gtk.Align.START)
        folder.connect("clicked", lambda *_: (os.makedirs(REC_DIR, exist_ok=True), self.open_path(REC_DIR)))
        box.pack_start(folder, False, False, 6)
        return box

    # -------------------------------------------------- navigation
    def show_page(self, name):
        if name == "home":
            self.refresh_resume_card()
        if name == "recordings":
            self.refresh_recordings()
        self.stack.set_visible_child_name(name)

    def refresh_recordings(self):
        for r in self.rec_list.get_children():
            self.rec_list.remove(r)
        files = []
        if os.path.isdir(REC_DIR):
            for f in os.listdir(REC_DIR):
                p = os.path.join(REC_DIR, f)
                if os.path.isfile(p):
                    files.append((os.path.getmtime(p), p))
        if not files:
            row = Gtk.ListBoxRow(activatable=False)
            row.path = REC_DIR
            row.add(label("No recordings yet. Use ● Record while watching.", "ft-muted"))
            self.rec_list.add(row)
        for mt, p in sorted(files, reverse=True):
            row = Gtk.ListBoxRow()
            row.path = p
            b = Gtk.Box(spacing=12)
            b.pack_start(label(os.path.basename(p)), True, True, 0)
            size = os.path.getsize(p) / 1e6
            b.pack_start(label("%s   %.1f MB" % (time.strftime("%Y-%m-%d %H:%M", time.localtime(mt)), size), "ft-muted"), False, False, 0)
            row.add(b)
            self.rec_list.add(row)
        self.rec_list.show_all()

    # -------------------------------------------------- loading
    def run_bg(self, work, done, fail):
        def runner():
            try:
                res = work()
                GLib.idle_add(done, res)
            except Exception as e:  # noqa: BLE001
                GLib.idle_add(fail, str(e) or e.__class__.__name__)
        threading.Thread(target=runner, daemon=True).start()

    def do_xtream(self):
        server, user, pw = self.x_server.get_text(), self.x_user.get_text(), self.x_pass.get_text()
        if not (server and user and pw):
            self.set_status(self.x_status, "Enter server URL, username and password.", True)
            return
        self.set_status(self.x_status, "Connecting…")
        x = Xtream(server, user, pw)

        def work():
            info = x.login()
            return info, x.live()

        def done(res):
            info, items = res
            entry = {"type": "xtream", "server": x.server, "username": x.username, "password": pw}
            self.cfg["xtream"] = entry if self.x_remember.get_active() else {}
            self.cfg["last"] = entry if self.x_remember.get_active() else None
            save_config(self.cfg)
            self.xtream = x
            exp = info.get("user_info", {}).get("exp_date")
            extra = ""
            if exp and str(exp).isdigit():
                extra = "  •  expires " + time.strftime("%Y-%m-%d", time.localtime(int(exp)))
            self.set_status(self.x_status, "Connected.", ok=True)
            self.open_browser(items, "%s @ %s%s" % (x.username, x.server, extra), movies=True)

        self.run_bg(work, done, lambda e: self.set_status(self.x_status, "Could not connect: " + e, True))

    def do_m3u(self):
        src = self.m_src.get_text().strip()
        if not src:
            self.set_status(self.m_status, "Paste a playlist link or choose a file.", True)
            return
        self.set_status(self.m_status, "Loading playlist…")

        def done(items):
            entry = {"type": "m3u", "source": src}
            self.cfg["m3u"] = entry
            self.cfg["last"] = entry
            save_config(self.cfg)
            self.xtream = None
            self.set_status(self.m_status, "Loaded %d channels." % len(items), ok=True)
            self.open_browser(items, src, movies=False)

        self.run_bg(lambda: load_m3u(src), done, lambda e: self.set_status(self.m_status, "Could not load playlist: " + e, True))

    def resume_last(self):
        last = self.cfg.get("last") or {}
        if last.get("type") == "xtream":
            self.x_server.set_text(last.get("server", ""))
            self.x_user.set_text(last.get("username", ""))
            self.x_pass.set_text(last.get("password", ""))
            self.show_page("xtream")
            self.do_xtream()
        elif last.get("type") == "m3u":
            self.m_src.set_text(last.get("source", ""))
            self.show_page("m3u")
            self.do_m3u()

    def pick_m3u_file(self, *_):
        dlg = Gtk.FileChooserNative.new("Open playlist", self, Gtk.FileChooserAction.OPEN, "Open", "Cancel")
        flt = Gtk.FileFilter()
        flt.set_name("Playlists")
        for pat in ("*.m3u", "*.m3u8", "*.M3U", "*.M3U8"):
            flt.add_pattern(pat)
        dlg.add_filter(flt)
        if dlg.run() == Gtk.ResponseType.ACCEPT:
            self.m_src.set_text(dlg.get_filename())
            self.do_m3u()

    def set_status(self, lb, text, error=False, ok=False):
        lb.set_text(text)
        ctx = lb.get_style_context()
        for c in ("ft-error", "ft-ok"):
            ctx.remove_class(c)
        if error:
            ctx.add_class("ft-error")
        elif ok:
            ctx.add_class("ft-ok")

    def open_browser(self, items, source, movies):
        self.kind.set_visible(movies)
        self._quiet_kind = True
        self.kind.set_active_id("live")
        self._quiet_kind = False
        self.src_label.set_text(source)
        self.fill(items)
        self.show_page("browser")

    def load_kind(self):
        if getattr(self, "_quiet_kind", False) or not getattr(self, "xtream", None):
            return
        kind = self.kind.get_active_id()
        self.now.set_text("Loading %s…" % ("movies" if kind == "movies" else "live TV"))
        work = self.xtream.movies if kind == "movies" else self.xtream.live
        self.run_bg(work, lambda items: (self.fill(items), self.now.set_text("%d items" % len(items))),
                    lambda e: self.now.set_text("Could not load: " + e))

    def fill(self, items):
        self.items = items
        for lb in (self.groups, self.filter_list):
            for c in lb.get_children():
                lb.remove(c)
        groups = []
        seen = set()
        for it in items:
            if it["group"] not in seen:
                seen.add(it["group"])
                groups.append(it["group"])
        all_row = Gtk.ListBoxRow()
        all_row.group = None
        all_row.add(label("All  (%d)" % len(items)))
        self.groups.add(all_row)
        counts = {}
        for it in items:
            counts[it["group"]] = counts.get(it["group"], 0) + 1
        for g in groups:
            r = Gtk.ListBoxRow()
            r.group = g
            lb = label("%s  (%d)" % (g, counts[g]))
            lb.set_ellipsize(Pango.EllipsizeMode.END)
            r.add(lb)
            self.groups.add(r)
        for it in items:
            r = Gtk.ListBoxRow()
            r.item = it
            r.search_key = it["name"].lower()
            b = Gtk.Box(spacing=12)
            b.pack_start(Gtk.Image.new_from_icon_name("video-display-symbolic", Gtk.IconSize.MENU), False, False, 0)
            n = label(it["name"])
            n.set_ellipsize(Pango.EllipsizeMode.END)
            b.pack_start(n, True, True, 0)
            g = label(it["group"], "ft-muted")
            g.set_ellipsize(Pango.EllipsizeMode.END)
            g.set_max_width_chars(28)
            b.pack_start(g, False, False, 0)
            r.add(b)
            self.filter_list.add(r)
        self.groups.select_row(all_row)
        self.groups.show_all()
        self.filter_list.show_all()

    def row_visible(self, row):
        sel = self.groups.get_selected_row()
        if sel is not None and sel.group is not None and row.item["group"] != sel.group:
            return False
        q = self.search.get_text().strip().lower()
        return not q or q in row.search_key

    # -------------------------------------------------- playback / recording
    def play_selected(self):
        row = self.filter_list.get_selected_row()
        if row is not None:
            self.play(row.item)

    def play(self, item):
        self.current = item
        if not shutil.which("mpv"):
            self.now.set_text("mpv is not installed.")
            return
        if self.player and self.player.poll() is None:
            self.player.terminate()
        self.player = subprocess.Popen([
            "mpv", "--force-window=immediate", "--title=FramTab — " + item["name"],
            "--user-agent=" + UA, "--cache=yes", "--demuxer-max-bytes=64MiB",
            "--keep-open=no", item["url"],
        ], stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, start_new_session=True)
        self.now.set_text("Now playing: " + item["name"])

    def toggle_record(self):
        if self.recorder and self.recorder.poll() is None:
            self.stop_record()
            return
        item = getattr(self, "current", None)
        if item is None:
            row = self.filter_list.get_selected_row()
            item = row.item if row else None
        if item is None:
            self.now.set_text("Select a channel to record.")
            return
        if not shutil.which("ffmpeg"):
            self.now.set_text("ffmpeg is not installed.")
            return
        os.makedirs(REC_DIR, exist_ok=True)
        self.rec_file = os.path.join(REC_DIR, "%s %s.ts" % (safe_filename(item["name"]), time.strftime("%Y-%m-%d %H-%M-%S")))
        self.recorder = subprocess.Popen([
            "ffmpeg", "-hide_banner", "-loglevel", "error", "-user_agent", UA,
            "-i", item["url"], "-map", "0", "-c", "copy", "-f", "mpegts", self.rec_file,
        ], stdin=subprocess.PIPE, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, start_new_session=True)
        self.rec_btn.set_label("■  Stop recording")
        add_class(self.rec_btn, "active")
        self.now.set_text("Recording: " + item["name"])
        GLib.timeout_add_seconds(2, self.watch_recorder)

    def watch_recorder(self):
        if self.recorder and self.recorder.poll() is None:
            return True
        if self.recorder:
            self.finish_record()
        return False

    def stop_record(self):
        try:
            self.recorder.stdin.write(b"q")
            self.recorder.stdin.flush()
            self.recorder.wait(timeout=5)
        except Exception:  # noqa: BLE001
            try:
                os.killpg(self.recorder.pid, signal.SIGINT)
            except Exception:  # noqa: BLE001
                pass
        self.finish_record()

    def finish_record(self):
        self.recorder = None
        self.rec_btn.set_label("●  Record")
        self.rec_btn.get_style_context().remove_class("active")
        if self.rec_file and os.path.exists(self.rec_file):
            self.now.set_text("Saved: " + os.path.basename(self.rec_file))

    def open_path(self, path):
        if path and os.path.exists(path):
            if os.path.isfile(path) and shutil.which("mpv"):
                subprocess.Popen(["mpv", "--force-window=immediate", path], start_new_session=True,
                                 stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
            else:
                subprocess.Popen(["xdg-open", path], start_new_session=True,
                                 stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)

    def on_close(self, *_):
        if self.recorder and self.recorder.poll() is None:
            self.stop_record()
        return False


class App(Gtk.Application):
    def __init__(self):
        super().__init__(application_id="bd.ftdesk.FramTab")

    def do_activate(self):
        win = self.get_active_window()
        if win is None:
            settings = Gtk.Settings.get_default()
            settings.set_property("gtk-application-prefer-dark-theme", True)
            provider = Gtk.CssProvider()
            provider.load_from_data(CSS)
            Gtk.StyleContext.add_provider_for_screen(Gdk.Screen.get_default(), provider,
                                                     Gtk.STYLE_PROVIDER_PRIORITY_APPLICATION)
            win = FramTab(self)
        win.present()


def main():
    App().run(None)


if __name__ == "__main__":
    main()
