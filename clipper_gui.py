"""
Stream Highlight Clipper - desktop window (free: customtkinter).
Setup (once):  py -3.12 -m pip install customtkinter
Run:           py -3.12 clipper_gui.py
Keep this file in the same folder as highlight_clipper.py.
"""
import datetime
import importlib.util
import json
import os
import queue
import re
import shutil
import subprocess
import sys
import tempfile
import threading
import time
import webbrowser
from pathlib import Path
import tkinter as tk
from tkinter import filedialog, messagebox

import customtkinter as ctk

HERE = Path(__file__).resolve().parent
ENGINE = HERE / "highlight_clipper.py"
REPORT_FILE = HERE / "channel_coach_report.md"
QUEUE_FILE = HERE / "upload_queue.json"        # clips waiting for YouTube or for the AI
HISTORY_FILE = HERE / "upload_history.json"    # every finished upload
FACE_FILE = HERE / "facecam_box.txt"           # remembers your facecam area
SETTINGS_FILE = HERE / "gui_settings.json"     # your last settings
PRESETS_FILE = HERE / "gui_presets.json"       # your saved presets
PYTHON = Path(sys.executable)
if PYTHON.name.lower() == "pythonw.exe":  # started without a console: use the normal python
    PYTHON = PYTHON.with_name("python.exe")
PYTHON = str(PYTHON)
VERSION = "3.2.1"

VIDEO_TYPES = [("Videos", "*.mp4 *.mkv *.mov *.webm *.ts"), ("All files", "*.*")]
SPEECH_DEVICES = {"Auto (NVIDIA GPU if it works)": "auto", "CPU only": "cpu"}
LANGS = {"Auto-detect": None, "English": "en", "Hindi": "hi", "Hinglish": "hinglish"}
VSTYLES = {"Gameplay on blurred background": "blur", "Zoom into the centre": "crop",
           "Follow the face (talking / IRL streams)": "track",
           "Gameplay on top + face below (gaming with facecam)": "facecam"}
LAYOUT_TEXT = {"blur": ("Blur fill", "Full screen on a blurred copy"),
               "crop": ("Centre zoom", "Zoom into the middle"),
               "track": ("Follow face", "Keeps your face in frame"),
               "facecam": ("Game + facecam", "Gameplay on top, face below")}
AI_CHOICES = {"Off": "none", "Gemini (free key)": "gemini", "Ollama (runs on your PC)": "ollama"}
AI_HINTS = {"none": "Titles are plain. Turn AI on for smart titles, descriptions, tags and hashtags.",
            "gemini": "Use your Gemini API key. Available models and quotas depend on your project.",
            "ollama": "Runs on your own PC. Install Ollama, open it, then run: ollama pull qwen2.5vl:7b"}
AUTO_MODEL = "Auto (fast, recommended)"
QUALITY = {"720p": 720, "1080p (recommended)": 1080, "1440p": 1440, "4K (2160p)": 2160}
SENS = {"Only the big moments": 1, "Balanced (recommended)": 2, "Catch more clips": 3}

# ---- look ----
BG, SIDE, CARD, CARD2 = "#0b0d14", "#0f121c", "#151927", "#1b2033"
LINE, INPUT = "#262c45", "#0e111b"
TXT, MUTED, DIM = "#e8eaf2", "#8b92a9", "#5b6379"
OK, WARN, BAD, INFO = "#34d399", "#fbbf24", "#f87171", "#60a5fa"
ACCENTS = {"Violet": "#7c5cff", "Blue": "#3b82f6", "Rose": "#f43f5e",
           "Emerald": "#10b981", "Orange": "#f97316"}
FONT = "Segoe UI"
MONO = "Consolas"

ctk.set_appearance_mode("dark")
ctk.set_default_color_theme("blue")


def shade(color, factor):
    """Darker (<1) or lighter (>1) version of a #rrggbb colour."""
    r, g, b = (int(color[i:i + 2], 16) for i in (1, 3, 5))
    return "#%02x%02x%02x" % tuple(min(255, int(v * factor)) for v in (r, g, b))


def rrect(cv, x1, y1, x2, y2, r, **kw):
    pts = [x1 + r, y1, x2 - r, y1, x2, y1, x2, y1 + r, x2, y2 - r, x2, y2, x2 - r, y2,
           x1 + r, y2, x1, y2, x1, y2 - r, x1, y1 + r, x1, y1]
    return cv.create_polygon(pts, smooth=True, **kw)


def draw_phone(cv, kind, accent):
    """A tiny drawing of what each vertical layout looks like."""
    cv.delete("all")
    rrect(cv, 8, 4, 104, 186, 16, fill="#07080d", outline="#3a4160", width=2)
    x1, x2, y1, y2 = 15, 97, 13, 177
    game, game2, dark = "#4f6fe0", "#7b9bff", "#1c1f33"
    if kind == "blur":
        cv.create_rectangle(x1, y1, x2, y2, fill="#241d52", outline="")
        cv.create_oval(x1 + 3, y1 + 4, x2 - 3, 84, fill="#3a2f7d", outline="")
        cv.create_oval(x1 + 3, 108, x2 - 3, y2 - 4, fill="#2f2767", outline="")
        cv.create_rectangle(x1, 74, x2, 118, fill=game, outline="")
        cv.create_rectangle(x1, 74, x2, 92, fill=game2, outline="")
        cv.create_rectangle(x1 + 6, 104, x1 + 30, 108, fill="#c7d4ff", outline="")
    elif kind == "crop":
        cv.create_rectangle(x1, y1, x2, y2, fill=game, outline="")
        cv.create_rectangle(x1, y1, x2, 70, fill=game2, outline="")
        cv.create_line(56, 85, 56, 105, fill="white", width=2)
        cv.create_line(46, 95, 66, 95, fill="white", width=2)
        cv.create_rectangle(x1 + 6, y2 - 14, x1 + 40, y2 - 9, fill="#c7d4ff", outline="")
    elif kind == "track":
        cv.create_rectangle(x1, y1, x2, y2, fill=dark, outline="")
        cv.create_oval(34, 66, 78, 110, fill="#f2c4a0", outline="")
        cv.create_oval(46, 83, 50, 87, fill="#3b2f2f", outline="")
        cv.create_oval(62, 83, 66, 87, fill="#3b2f2f", outline="")
        cv.create_arc(46, 90, 66, 104, start=200, extent=140, style="arc", outline="#3b2f2f", width=2)
        for (cx, cy, dx, dy) in ((28, 60, 1, 1), (84, 60, -1, 1), (28, 116, 1, -1), (84, 116, -1, -1)):
            cv.create_line(cx, cy, cx + 10 * dx, cy, fill=accent, width=3)
            cv.create_line(cx, cy, cx, cy + 10 * dy, fill=accent, width=3)
    else:  # facecam
        cv.create_rectangle(x1, y1, x2, 108, fill=game, outline="")
        cv.create_rectangle(x1, y1, x2, 60, fill=game2, outline="")
        cv.create_rectangle(x1 + 6, 94, x1 + 36, 99, fill="#c7d4ff", outline="")
        cv.create_rectangle(x1, 108, x2, y2, fill=dark, outline="")
        cv.create_oval(38, 124, 74, 160, fill="#f2c4a0", outline="")
        cv.create_oval(48, 138, 52, 142, fill="#3b2f2f", outline="")
        cv.create_oval(60, 138, 64, 142, fill="#3b2f2f", outline="")
        cv.create_line(x1, 108, x2, 108, fill=accent, width=2)


class LayoutPicker(ctk.CTkFrame):
    """Four clickable layout cards. Has get()/set() like a drop-down menu."""

    def __init__(self, master, command=None, accent="#7c5cff"):
        super().__init__(master, fg_color="transparent")
        self.command, self.accent = command, accent
        self.value = next(iter(VSTYLES))
        self.tiles = {}
        big = ctk.CTkFont(family=FONT, size=13, weight="bold")
        small = ctk.CTkFont(family=FONT, size=11)
        for i, (label, kind) in enumerate(VSTYLES.items()):
            self.columnconfigure(i, weight=1, uniform="tile")
            tile = ctk.CTkFrame(self, fg_color=CARD2, corner_radius=14, border_width=2, border_color=LINE)
            tile.grid(row=0, column=i, padx=5, sticky="nsew")
            cv = tk.Canvas(tile, width=112, height=190, bg=CARD2, highlightthickness=0, cursor="hand2")
            cv.pack(padx=12, pady=(12, 4))
            name = ctk.CTkLabel(tile, text=LAYOUT_TEXT[kind][0], font=big, text_color=TXT)
            name.pack(padx=8)
            sub = ctk.CTkLabel(tile, text=LAYOUT_TEXT[kind][1], font=small, text_color=MUTED,
                               wraplength=130, justify="center")
            sub.pack(padx=8, pady=(0, 12))
            for w in (tile, cv, name, sub):
                w.bind("<Button-1>", lambda e, l=label: self.set(l, True))
            self.tiles[label] = (tile, cv, kind)
        self.restyle()

    def restyle(self, accent=None):
        self.accent = accent or self.accent
        for label, (tile, cv, kind) in self.tiles.items():
            draw_phone(cv, kind, self.accent)
            tile.configure(border_color=self.accent if label == self.value else LINE)

    def get(self):
        return self.value

    def set(self, label, notify=False):
        if label in self.tiles:
            self.value = label
            self.restyle()
            if notify and self.command:
                self.command(label)


# ---------- helpers that do not need the window ----------
def read_note(path):
    """Title, description, tags and publish time from the .txt note next to a clip."""
    note = Path(path).with_suffix(".txt")
    title, desc, tags, publish = Path(path).stem, "", "", ""
    try:
        lines = note.read_text(encoding="utf-8").splitlines()
    except OSError:
        return {"title": title, "description": desc, "tags": tags, "publish": publish}
    if lines and lines[-1].startswith("Publish at:"):
        publish = lines.pop().split(":", 1)[1].strip()
    if lines and lines[-1].startswith("Tags:"):
        tags = lines.pop().split(":", 1)[1].strip()
    while lines and not lines[-1].strip():
        lines.pop()
    if lines:
        title = lines[0].strip() or title
        desc = "\n".join(lines[1:]).strip()
    return {"title": title, "description": desc, "tags": tags, "publish": publish}


def write_note(path, title, desc, tags, publish=""):
    Path(path).with_suffix(".txt").write_text(
        f"{title}\n\n{desc}\n\nTags: {tags}\nPublish at: {publish or 'immediately'}\n",
        encoding="utf-8")


def load_json(path, default):
    try:
        data = json.loads(Path(path).read_text(encoding="utf-8"))
        return data if isinstance(data, type(default)) else default
    except (OSError, ValueError):
        return default


def save_json(path, data):
    tmp = Path(str(path) + ".tmp")
    tmp.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
    os.replace(tmp, path)


def human_size(n):
    return f"{n / 1e9:.1f} GB" if n >= 1e9 else f"{n / 1e6:.0f} MB" if n >= 1e6 else f"{n / 1e3:.0f} KB"


def read_key(name):
    try:
        return (HERE / name).read_text(encoding="utf-8").strip()
    except OSError:
        return ""


def health_checks(out_dir=None, buffer_dir=None):
    """[(name, 'ok'|'warn'|'bad', detail)] - everything that commonly goes wrong on a new PC."""
    def has(mod):
        try:
            return importlib.util.find_spec(mod) is not None
        except (ImportError, ValueError):
            return False
    rows = []
    ff = shutil.which("ffmpeg") and shutil.which("ffprobe")
    rows.append(("FFmpeg", "ok" if ff else "bad",
                 "Found" if ff else "Not found. Install FFmpeg and add it to PATH."))
    rows.append(("Speech engine (captions, AI titles)",
                 "ok" if has("faster_whisper") else "bad",
                 "Installed" if has("faster_whisper") else "Run: python -m pip install faster-whisper"))
    rows.append(("Face layouts (OpenCV)", "ok" if has("cv2") else "warn",
                 "Installed" if has("cv2") else "Not installed: face layouts fall back to blur"))
    js = shutil.which("deno") or shutil.which("node")
    if not has("yt_dlp"):
        rows.append(("Video links (yt-dlp)", "warn",
                     "Not installed. For video links run: py -3.12 -m pip install -U \"yt-dlp[default]\""))
    elif not js:
        rows.append(("Video links (yt-dlp)", "warn",
                     "Installed, but YouTube links also need Deno: winget install DenoLand.Deno"))
    else:
        rows.append(("Video links (yt-dlp)", "ok", "Installed, with a JavaScript tool for YouTube"))
    ai, yt = read_key("ai_key.txt"), read_key("youtube_api_key.txt")
    rows.append(("Gemini key", "ok" if ai else "warn",
                 "ai_key.txt found" if ai else "No ai_key.txt: AI titles are off until you add one"))
    if yt and ai and yt == ai:
        rows.append(("YouTube API key", "warn", "Same key as the Gemini key: it will be rejected. "
                     "Use a separate YouTube Data API key, or delete youtube_api_key.txt"))
    else:
        rows.append(("YouTube API key (optional)", "ok" if yt else "warn",
                     "youtube_api_key.txt found" if yt else "Not set: trending check is skipped"))
    google = has("googleapiclient") and has("google_auth_oauthlib")
    if not google:
        rows.append(("YouTube uploading", "bad",
                     "Run: python -m pip install google-api-python-client google-auth-oauthlib"))
    elif not (HERE / "client_secret.json").is_file():
        rows.append(("YouTube uploading", "warn", "client_secret.json missing (see README)"))
    elif not (HERE / "youtube_token.json").is_file():
        rows.append(("YouTube uploading", "warn", "Ready. You sign in the first time you upload"))
    else:
        rows.append(("YouTube uploading", "ok", "Signed in"))
    for name, folder in (("Disk space for clips", out_dir), ("Disk space for recordings", buffer_dir)):
        if not folder:
            continue
        probe = Path(folder)
        probe = probe if probe.is_absolute() else HERE / probe
        while not probe.exists() and probe.parent != probe:
            probe = probe.parent
        try:
            free = shutil.disk_usage(probe).free / 1e9
            rows.append((name, "ok" if free >= 10 else "warn" if free >= 3 else "bad",
                         f"{free:.0f} GB free on {probe.anchor or probe}"))
        except OSError:
            pass
    return rows


def render_markdown(box, text, accent):
    """Show simple markdown (# headings, - bullets, **bold**, _italics_) in a CTkTextbox."""
    tb = box._textbox
    tb.configure(state="normal")
    tb.delete("1.0", "end")
    tb.tag_config("h1", font=(FONT, 20, "bold"), foreground=TXT, spacing1=6, spacing3=8)
    tb.tag_config("h2", font=(FONT, 15, "bold"), foreground=accent, spacing1=14, spacing3=4)
    tb.tag_config("b", font=(FONT, 13, "bold"), foreground=TXT)
    tb.tag_config("i", font=(FONT, 12, "italic"), foreground=MUTED)
    tb.tag_config("li", lmargin1=12, lmargin2=26, spacing3=3)
    for raw in text.splitlines():
        line = raw.rstrip()
        if line.startswith("# "):
            tb.insert("end", line[2:] + "\n", "h1")
        elif line.startswith("## "):
            tb.insert("end", line[3:] + "\n", "h2")
        else:
            bullet = line.startswith("- ")
            body = line[2:] if bullet else line
            tags = ("li",) if bullet else ()
            if bullet:
                tb.insert("end", "•  ", tags)
            for part in re.split(r"(\*\*[^*]+\*\*|_[^_]+_)", body):
                if part.startswith("**") and part.endswith("**") and len(part) > 4:
                    tb.insert("end", part[2:-2], tags + ("b",))
                elif part.startswith("_") and part.endswith("_") and len(part) > 2:
                    tb.insert("end", part[1:-1], tags + ("i",))
                else:
                    tb.insert("end", part, tags)
            tb.insert("end", "\n")
    tb.configure(state="disabled")


def wget(w):
    return bool(w.get()) if isinstance(w, ctk.CTkSwitch) else w.get()


def wset(w, value):
    if isinstance(w, ctk.CTkEntry):
        w.delete(0, "end")
        w.insert(0, str(value))
    elif isinstance(w, ctk.CTkSwitch):
        w.select() if value else w.deselect()
    elif isinstance(w, LayoutPicker):
        w.set(value, True)
    elif isinstance(w, ctk.CTkComboBox):
        w.set(str(value))
    else:
        values = getattr(w, "_values", None)
        if values is None or value in values:
            w.set(value)
            cmd = getattr(w, "_command", None)
            if cmd and isinstance(w, ctk.CTkSegmentedButton):
                cmd(value)


SETTING_KEYS = ["mode", "vertical", "vstyle", "split", "zoom", "face_box", "auto_len", "min_len",
                "max_len", "captions", "cstyle", "lang", "model", "speech_dev", "gpu", "out", "buffer",
                "upload", "review", "keep_up", "keep_days", "ai", "privacy", "retry_hours",
                "title_entry", "auto_metadata", "game", "tags", "hashtags", "description", "credit",
                "playlist", "thumbnail", "publish_at", "publish_gap", "made_for_kids", "niche", "ai_model",
                "top", "fixed", "smart", "chat", "sens", "sound", "quality", "delete_after"]
NOT_IN_PRESETS = {"mode", "niche"}


NAV = [("home", "Home", "⌂"), ("clip", "Clip", "✂"), ("style", "Style", "◐"),
       ("titles", "Titles & AI", "✦"), ("upload", "Upload", "↑"), ("library", "Library", "▤"),
       ("coach", "Coach", "◎"), ("settings", "Settings", "⚙")]
PAGE_INFO = {
    "home": ("Home", "Your channel at a glance, and everything that needs attention."),
    "clip": ("Clip", "Choose what to clip and how moments are picked."),
    "style": ("Style", "How the finished clips look: layout, facecam and captions."),
    "titles": ("Titles & AI", "Let AI write titles, descriptions, tags and hashtags."),
    "upload": ("Upload", "Publishing, schedule, and clips waiting for YouTube."),
    "library": ("Library", "Review, edit and upload the clips you have made."),
    "coach": ("Coach", "Learns from your YouTube numbers: what to post and when."),
    "settings": ("Settings", "Look, folders and saved presets."),
}


class App(ctk.CTk):
    def __init__(self):
        super().__init__()
        self.configure(fg_color=BG)
        self.title("Stream Highlight Clipper")
        self.geometry("1360x880")
        self.minsize(1160, 760)
        self.accent_name, self.accent = "Violet", ACCENTS["Violet"]
        self.accent_items, self._fonts, self.pages, self.nav = [], {}, {}, {}
        self.job_buttons, self.stat_vals, self.swatch_btns = [], {}, {}
        self.scrollers = {}
        self.stat_labels = {}
        self.proc, self.live_run, self.review_run = None, False, False
        self.lines = queue.Queue()
        self.ui_calls = queue.Queue()  # small jobs from background threads, run on the window thread
        self.stop_file = Path(tempfile.gettempdir()) / "hc_stop.flag"
        self.stats, self.last_run, self.run_started = {}, "", 0.0
        self.page_name, self.log_visible = None, True
        self.lib_rows, self.lib_current = [], None
        self.columnconfigure(1, weight=1)
        self.rowconfigure(0, weight=1)
        self.build_sidebar()
        self.build_main()
        self.build_home(self.new_page("home"))
        self.build_clip(self.new_page("clip"))
        self.build_style(self.new_page("style"))
        self.build_titles(self.new_page("titles"))
        self.build_upload(self.new_page("upload"))
        self.build_library(self.new_page("library"))
        self.build_coach(self.new_page("coach"))
        self.build_settings(self.new_page("settings"))
        self.defaults = self.collect_settings()
        self.on_mode("Video file")
        self.on_layout()
        self.on_ai()
        self.load_settings()
        self.show_page("home")
        self.protocol("WM_DELETE_WINDOW", self.on_close)
        self.bind("<Control-Return>", lambda e: self.start())
        self.after(150, self.poll)
        self.queue_tick()

    # ---------- widget factory ----------
    def f(self, size=13, weight="normal", family=None):
        key = (size, weight, family)
        if key not in self._fonts:
            self._fonts[key] = ctk.CTkFont(family=family or FONT, size=size, weight=weight)
        return self._fonts[key]

    def label(self, parent, text, size=13, weight="normal", color=TXT, wrap=0, **kw):
        return ctk.CTkLabel(parent, text=text, font=self.f(size, weight), text_color=color,
                            wraplength=wrap, anchor="w", justify="left", **kw)

    def button(self, parent, text, command, kind="primary", width=0, height=36):
        colors = {"primary": (self.accent, shade(self.accent, .85), "#ffffff"),
                  "danger": ("#3a1f27", "#52262f", BAD),
                  "ghost": (CARD2, LINE, TXT)}[kind]
        opts = {"width": width} if width else {}
        b = ctk.CTkButton(parent, text=text, command=command, height=height, corner_radius=10,
                          fg_color=colors[0], hover_color=colors[1], text_color=colors[2],
                          text_color_disabled=DIM, font=self.f(13, "bold"), **opts)
        if kind == "primary":
            self.accent_items.append((b, "button"))
        return b

    def card(self, parent, title="", subtitle=""):
        outer = ctk.CTkFrame(parent, fg_color=CARD, corner_radius=16, border_width=1, border_color=LINE)
        outer.pack(fill="x", padx=2, pady=(0, 14))
        if title:
            head = ctk.CTkFrame(outer, fg_color="transparent")
            head.pack(fill="x", padx=20, pady=(16, 0))
            self.label(head, title, 15, "bold").pack(anchor="w")
            if subtitle:
                self.label(head, subtitle, 12, color=MUTED, wrap=760).pack(anchor="w", pady=(2, 0))
        body = ctk.CTkFrame(outer, fg_color="transparent")
        body.pack(fill="x", padx=20, pady=(12, 16))
        body.card = outer
        return body

    def row(self, box):
        r = ctk.CTkFrame(box, fg_color="transparent")
        r.pack(fill="x")
        return r

    def _holder(self, box, label, inline):
        holder = ctk.CTkFrame(box, fg_color="transparent")
        if inline:
            holder.pack(side="left", fill="x", expand=True, padx=(0, 12), pady=(0, 10))
        else:
            holder.pack(fill="x", pady=(0, 10))
        self.label(holder, label, 12, color=MUTED).pack(anchor="w", pady=(0, 4))
        return holder

    def field(self, box, label, default="", hint="", inline=False, placeholder=""):
        holder = self._holder(box, label, inline)
        e = ctk.CTkEntry(holder, height=36, corner_radius=9, fg_color=INPUT, border_color=LINE,
                         border_width=1, text_color=TXT, placeholder_text=placeholder,
                         placeholder_text_color=DIM, font=self.f(13))
        if default:
            e.insert(0, default)
        e.pack(fill="x")
        if hint:
            self.label(holder, hint, 11, color=DIM, wrap=520).pack(anchor="w", pady=(3, 0))
        return e

    def file_field(self, box, label, types, placeholder=""):
        holder = self._holder(box, label, False)
        r = ctk.CTkFrame(holder, fg_color="transparent")
        r.pack(fill="x")
        e = ctk.CTkEntry(r, height=36, corner_radius=9, fg_color=INPUT, border_color=LINE, border_width=1,
                         text_color=TXT, placeholder_text=placeholder, placeholder_text_color=DIM,
                         font=self.f(13))
        e.pack(side="left", fill="x", expand=True)
        b = self.button(r, "Browse", lambda: self.browse(e, types), "ghost", width=84)
        b.pack(side="left", padx=(8, 0))
        return e, b

    def pick(self, box, label, values, default, inline=False, command=None):
        holder = self._holder(box, label, inline)
        m = ctk.CTkOptionMenu(holder, values=values, height=36, corner_radius=9, fg_color=INPUT,
                              button_color=CARD2, button_hover_color=LINE, text_color=TXT,
                              dropdown_fg_color=CARD, dropdown_hover_color=LINE,
                              dropdown_text_color=TXT, font=self.f(13), dropdown_font=self.f(13),
                              anchor="w", command=command)
        m.set(default)
        m.pack(fill="x")
        return m

    def toggle(self, box, title, desc="", on=True, command=None):
        r = ctk.CTkFrame(box, fg_color="transparent")
        r.pack(fill="x", pady=(2, 10))
        txt = ctk.CTkFrame(r, fg_color="transparent")
        txt.pack(side="left", fill="x", expand=True)
        self.label(txt, title, 13, "bold").pack(anchor="w")
        if desc:
            self.label(txt, desc, 11, color=MUTED, wrap=600).pack(anchor="w")
        sw = ctk.CTkSwitch(r, text="", width=48, switch_width=42, switch_height=22,
                           progress_color=self.accent, fg_color=LINE, button_color="#ffffff",
                           button_hover_color="#e5e7eb", command=command)
        if on:
            sw.select()
        sw.pack(side="right")
        self.accent_items.append((sw, "switch"))
        return sw

    def seg(self, box, values, default, command=None):
        s = ctk.CTkSegmentedButton(box, values=values, command=command, height=40, corner_radius=10,
                                   fg_color=INPUT, selected_color=self.accent,
                                   selected_hover_color=shade(self.accent, .85),
                                   unselected_color=INPUT, unselected_hover_color=CARD2,
                                   text_color=TXT, font=self.f(13, "bold"))
        s.set(default)
        self.accent_items.append((s, "seg"))
        return s

    def browse(self, entry, types):
        path = filedialog.askopenfilename(filetypes=types)
        if path:
            entry.delete(0, "end")
            entry.insert(0, path)

    # ---------- accent colour ----------
    def apply_accent(self):
        acc, hov = self.accent, shade(self.accent, .85)
        for w, kind in self.accent_items:
            try:
                if kind == "button":
                    w.configure(fg_color=acc, hover_color=hov)
                elif kind == "switch":
                    w.configure(progress_color=acc)
                elif kind == "seg":
                    w.configure(selected_color=acc, selected_hover_color=hov)
                elif kind == "progress":
                    w.configure(progress_color=acc)
                elif kind == "logo":
                    w.configure(fg_color=acc)
            except Exception:
                pass
        self.layout.restyle(acc)
        self.refresh_nav()
        self.refresh_swatches()
        self.chip_state()
        if self.page_name == "coach":
            self.refresh_coach()

    def set_accent(self, name):
        if name in ACCENTS:
            self.accent_name, self.accent = name, ACCENTS[name]
            self.apply_accent()
            self.save_settings()

    # ---------- shell: sidebar, header, dock ----------
    def build_sidebar(self):
        side = ctk.CTkFrame(self, width=240, fg_color=SIDE, corner_radius=0)
        side.grid(row=0, column=0, sticky="nsw")
        side.pack_propagate(False)
        brand = ctk.CTkFrame(side, fg_color="transparent")
        brand.pack(fill="x", padx=20, pady=(26, 26))
        logo = ctk.CTkLabel(brand, text="✂", width=44, height=44, corner_radius=13,
                            fg_color=self.accent, text_color="#ffffff", font=self.f(19, "bold"))
        logo.pack(side="left")
        self.accent_items.append((logo, "logo"))
        names = ctk.CTkFrame(brand, fg_color="transparent")
        names.pack(side="left", padx=12)
        self.label(names, "Highlight", 16, "bold").pack(anchor="w")
        self.label(names, "Clipper", 16, "bold", color=MUTED).pack(anchor="w")
        for key, text, icon in NAV:
            row = ctk.CTkFrame(side, fg_color="transparent", height=44)
            row.pack(fill="x", padx=12, pady=2)
            bar = ctk.CTkFrame(row, width=4, height=24, corner_radius=2, fg_color="transparent")
            bar.pack(side="left", padx=(0, 6))
            btn = ctk.CTkButton(row, text=f"  {icon}   {text}", anchor="w", height=42, corner_radius=11,
                                fg_color="transparent", hover_color=CARD2, text_color=MUTED,
                                font=self.f(14, "bold"), command=lambda k=key: self.show_page(k))
            btn.pack(side="left", fill="x", expand=True)
            self.nav[key] = (bar, btn)
        foot = ctk.CTkFrame(side, fg_color="transparent")
        foot.pack(side="bottom", fill="x", padx=20, pady=20)
        self.chip = self.label(foot, "●  Ready", 12, "bold", color=OK)
        self.chip.pack(anchor="w")
        self.label(foot, f"Version {VERSION}  ·  Ctrl+Enter to start", 11, color=DIM).pack(
            anchor="w", pady=(4, 0))

    def refresh_nav(self):
        for key, (bar, btn) in self.nav.items():
            on = key == self.page_name
            bar.configure(fg_color=self.accent if on else "transparent")
            btn.configure(fg_color=CARD2 if on else "transparent", text_color=TXT if on else MUTED)

    def chip_state(self):
        if self.proc:
            self.chip.configure(text="●  Working", text_color=self.accent)
        else:
            self.chip.configure(text="●  Ready", text_color=OK)

    def build_main(self):
        self.main = ctk.CTkFrame(self, fg_color="transparent")
        self.main.grid(row=0, column=1, sticky="nsew", padx=26)
        self.main.columnconfigure(0, weight=1)
        self.main.rowconfigure(1, weight=1)
        head = ctk.CTkFrame(self.main, fg_color="transparent")
        head.grid(row=0, column=0, sticky="ew", pady=(24, 14))
        left = ctk.CTkFrame(head, fg_color="transparent")
        left.pack(side="left")
        self.page_title = self.label(left, "", 28, "bold")
        self.page_title.pack(anchor="w")
        self.page_sub = self.label(left, "", 13, color=MUTED)
        self.page_sub.pack(anchor="w", pady=(2, 0))
        right = ctk.CTkFrame(head, fg_color="transparent")
        right.pack(side="right")
        self.preset_menu = ctk.CTkOptionMenu(
            right, values=["Presets"], width=170, height=36, corner_radius=10, fg_color=CARD,
            button_color=CARD2, button_hover_color=LINE, text_color=TXT, dropdown_fg_color=CARD,
            dropdown_hover_color=LINE, dropdown_text_color=TXT, font=self.f(13),
            dropdown_font=self.f(13), command=self.on_preset_pick)
        self.preset_menu.pack(side="left")
        self.button(right, "Save preset", self.save_preset_dialog, "ghost", width=104).pack(
            side="left", padx=(8, 0))
        self.button(right, "Delete", self.delete_preset, "ghost", width=70).pack(side="left", padx=(8, 0))
        self.host = ctk.CTkFrame(self.main, fg_color="transparent")
        self.host.grid(row=1, column=0, sticky="nsew")
        self.host.rowconfigure(0, weight=1)
        self.host.columnconfigure(0, weight=1)
        self.build_dock()
        self.refresh_presets()

    def build_dock(self):
        dock = ctk.CTkFrame(self.main, fg_color=CARD, corner_radius=18, border_width=1, border_color=LINE)
        dock.grid(row=2, column=0, sticky="ew", pady=(8, 20))
        top = ctk.CTkFrame(dock, fg_color="transparent")
        top.pack(fill="x", padx=18, pady=(16, 14))
        info = ctk.CTkFrame(top, fg_color="transparent")
        info.pack(side="left", fill="x", expand=True)
        self.status = self.label(info, "Ready. Choose a video on the Clip page and press Start.", 13,
                                 color=MUTED)
        self.status.pack(anchor="w", fill="x")
        self.progress = ctk.CTkProgressBar(info, height=8, corner_radius=4, fg_color=LINE,
                                           progress_color=self.accent)
        self.progress.set(0)
        self.progress.pack(fill="x", pady=(10, 0), padx=(0, 18))
        self.accent_items.append((self.progress, "progress"))
        btns = ctk.CTkFrame(top, fg_color="transparent")
        btns.pack(side="right")
        self.log_btn = self.button(btns, "Hide log", self.toggle_log, "ghost", width=90, height=44)
        self.log_btn.pack(side="left", padx=(0, 8))
        self.open_btn = self.button(btns, "Open clips folder", self.open_folder, "ghost", width=150, height=44)
        self.open_btn.pack(side="left", padx=(0, 8))
        self.stop_btn = self.button(btns, "Stop", self.stop, "danger", width=86, height=44)
        self.stop_btn.configure(state="disabled")
        self.stop_btn.pack(side="left", padx=(0, 8))
        self.start_btn = self.button(btns, "▶   Start", self.start, "primary", width=150, height=44)
        self.start_btn.pack(side="left")
        self.log_frame = ctk.CTkFrame(dock, fg_color="transparent")
        self.log_frame.pack(fill="x", padx=18, pady=(0, 18))
        self.log = ctk.CTkTextbox(self.log_frame, height=150, state="disabled", wrap="word",
                                  fg_color="#080a11", text_color="#c9cfe4", corner_radius=12,
                                  border_width=1, border_color=LINE, font=(MONO, 12))
        self.log.pack(fill="x")
        for tag, color in (("ok", OK), ("err", BAD), ("warn", WARN), ("info", INFO), ("dim", DIM)):
            self.log.tag_config(tag, foreground=color)
        self.log_visible = True
        self.toggle_log()  # start with the log hidden

    def toggle_log(self):
        self.log_visible = not self.log_visible
        if self.log_visible:
            self.log_frame.pack(fill="x", padx=18, pady=(0, 18))
        else:
            self.log_frame.pack_forget()
        self.log_btn.configure(text="Hide log" if self.log_visible else "Show log")

    def new_page(self, key):
        page = ctk.CTkFrame(self.host, fg_color="transparent")
        inner = ctk.CTkScrollableFrame(page, fg_color="transparent", corner_radius=0,
                                       scrollbar_button_color=LINE, scrollbar_button_hover_color=DIM)
        inner.pack(fill="both", expand=True)
        self.pages[key] = page
        self.scrollers[key] = inner
        return inner

    def show_page(self, key):
        for k, page in self.pages.items():
            page.grid_remove()
        self.pages[key].grid(row=0, column=0, sticky="nsew")
        try:
            self.scrollers[key]._parent_canvas.yview_moveto(0)  # every page opens at the top
        except Exception:
            pass
        self.page_name = key
        self.page_title.configure(text=PAGE_INFO[key][0])
        self.page_sub.configure(text=PAGE_INFO[key][1])
        self.refresh_nav()
        if key == "home":
            self.refresh_home()
        elif key == "library":
            self.refresh_library()
        elif key == "coach":
            self.refresh_coach()

    def job_button(self, parent, text, command, kind="ghost", width=0, height=36):
        b = self.button(parent, text, command, kind, width, height)
        self.job_buttons.append(b)
        return b

    # ======================= pages =======================
    def build_home(self, page):
        hero = ctk.CTkFrame(page, fg_color=CARD, corner_radius=18, border_width=1, border_color=LINE)
        hero.pack(fill="x", padx=2, pady=(0, 14))
        stripe = ctk.CTkFrame(hero, width=6, corner_radius=3, fg_color=self.accent)
        stripe.pack(side="left", fill="y", padx=(18, 0), pady=18)
        self.accent_items.append((stripe, "logo"))
        steps = ctk.CTkFrame(hero, fg_color=CARD2, corner_radius=14)
        steps.pack(side="right", padx=(0, 20), pady=18)
        for i, text in enumerate(("Find the best moments", "Style and caption them",
                                  "AI writes the title", "Upload or queue"), 1):
            r = ctk.CTkFrame(steps, fg_color="transparent")
            r.pack(fill="x", padx=16, pady=(14 if i == 1 else 4, 14 if i == 4 else 4))
            badge = ctk.CTkLabel(r, text=str(i), width=26, height=26, corner_radius=13,
                                 fg_color=self.accent, text_color="#ffffff", font=self.f(12, "bold"))
            badge.pack(side="left")
            self.accent_items.append((badge, "logo"))
            self.label(r, text, 13, color=TXT).pack(side="left", padx=(10, 20))
        body = ctk.CTkFrame(hero, fg_color="transparent")
        body.pack(side="left", fill="x", expand=True, padx=20, pady=18)
        self.label(body, "Turn streams into Shorts", 24, "bold").pack(anchor="w")
        self.label(body, "Pick a video or paste a live link, choose a look, and the app finds your best "
                         "moments, writes the titles and uploads them for you.", 13, color=MUTED,
                   wrap=640).pack(anchor="w", pady=(4, 14))
        row = ctk.CTkFrame(body, fg_color="transparent")
        row.pack(anchor="w")
        self.home_start = self.button(row, "▶   Start clipping", self.start, "primary", width=170, height=44)
        self.home_start.pack(side="left")
        self.button(row, "Choose a video", lambda: self.show_page("clip"), "ghost", width=140,
                    height=44).pack(side="left", padx=10)

        stats = ctk.CTkFrame(page, fg_color="transparent")
        stats.pack(fill="x", pady=(0, 14))
        for i, (key, text) in enumerate((("clips", "Clips on this PC"), ("today", "Uploaded today"),
                                         ("waiting", "Waiting to upload"), ("coach", "Last coach report"))):
            stats.columnconfigure(i, weight=1, uniform="stat")
            c = ctk.CTkFrame(stats, fg_color=CARD, corner_radius=16, border_width=1, border_color=LINE)
            c.grid(row=0, column=i, sticky="nsew", padx=(0 if i == 0 else 7, 0 if i == 3 else 7))
            val = self.label(c, "–", 28, "bold")
            val.pack(anchor="w", padx=18, pady=(16, 0))
            lab = self.label(c, text, 12, color=MUTED)
            lab.pack(anchor="w", padx=18, pady=(0, 16))
            self.stat_vals[key] = val
            self.stat_labels[key] = lab

        cols = ctk.CTkFrame(page, fg_color="transparent")
        cols.pack(fill="x")
        cols.columnconfigure(0, weight=3, uniform="home")
        cols.columnconfigure(1, weight=2, uniform="home")
        left = ctk.CTkFrame(cols, fg_color="transparent")
        left.grid(row=0, column=0, sticky="new", padx=(0, 7))
        right = ctk.CTkFrame(cols, fg_color="transparent")
        right.grid(row=0, column=1, sticky="new", padx=(7, 0))
        self.health_box = self.card(left, "System check", "Everything the app needs, in one place.")
        self.health_list = ctk.CTkFrame(self.health_box, fg_color="transparent")
        self.health_list.pack(fill="x")
        self.button(self.health_box, "Re-check", self.refresh_health, "ghost", width=100).pack(
            anchor="w", pady=(8, 0))
        q = self.card(right, "Quick actions")
        for text, cmd in (("Upload waiting clips", self.start_retry), ("Analyse my channel", self.start_coach),
                          ("Test AI connection", self.start_ai_test), ("Test GPU speech", self.start_gpu_test)):
            self.job_button(q, text, cmd, width=0).pack(fill="x", pady=(0, 8))
        self.button(q, "Review clips in Library", lambda: self.show_page("library"), "ghost").pack(fill="x")
        lr = self.card(right, "Last run")
        self.last_run_label = self.label(lr, "Nothing yet. Press Start to make your first clips.", 13,
                                         color=MUTED, wrap=300)
        self.last_run_label.pack(anchor="w")

    def build_clip(self, page):
        b = self.card(page, "What to clip")
        self.mode = self.seg(b, ["Video file", "Video link", "Live stream"], "Video file", self.on_mode)
        self.mode.pack(fill="x", pady=(0, 14))
        self.src_label = self.label(b, "Video file", 12, color=MUTED)
        self.src_label.pack(anchor="w", pady=(0, 4))
        r = ctk.CTkFrame(b, fg_color="transparent")
        r.pack(fill="x")
        self.source = ctk.CTkEntry(r, height=38, corner_radius=9, fg_color=INPUT, border_color=LINE,
                                   border_width=1, text_color=TXT, font=self.f(13),
                                   placeholder_text="Choose a recording, or paste a live link",
                                   placeholder_text_color=DIM)
        self.source.pack(side="left", fill="x", expand=True)
        self.src_browse = self.button(r, "Browse", lambda: self.browse(self.source, VIDEO_TYPES),
                                      "ghost", width=96, height=38)
        self.src_browse.pack(side="left", padx=(8, 0))

        b = self.card(page, "Clip length", "Auto length follows how long the excitement lasts.")
        self.len_card = b.card
        r = self.row(b)
        self.min_len = self.field(r, "Shortest clip (seconds)", "15", inline=True)
        self.max_len = self.field(r, "Longest clip (seconds)", "90", inline=True)

        b = self.card(page, "Video link options",
                      "Save space: nothing big is downloaded. The app listens to the audio to find the "
                      "moments, then fetches only the few seconds of each clip. Each piece is deleted "
                      "as soon as its clip is made.")
        self.link_box = b
        self.quality = self.pick(b, "Source quality (higher = a bigger download for each clip)",
                                 list(QUALITY), "1080p (recommended)")

        b = self.card(page, "Finding the moments")
        self.video_box = b
        r = self.row(b)
        self.top = self.field(r, "How many clips", "10", inline=True)
        self.fixed = self.field(r, "Length if auto length is off (seconds)", "30", inline=True)
        self.smart = self.toggle(b, "Smart clip picking", "Looks for an excited voice, not just loud sound.")
        self.auto_len = self.toggle(b, "Auto length", "Each clip lasts as long as the hype does.")
        self.chat, _ = self.file_field(b, "Chat file (optional, YouTube or Twitch .json)",
                                       [("Chat files", "*.json")])

        b = self.card(page, "Live options")
        self.live_box = b
        self.sens = self.pick(b, "Hype sensitivity", list(SENS), "Balanced (recommended)")

    def build_style(self, page):
        b = self.card(page, "Vertical video", "Shorts, Reels and TikTok are 9:16. Pick how the picture is arranged.")
        self.layout_card = b.card
        self.vertical = self.toggle(b, "Make vertical 9:16 clips", on=True)
        self.layout = LayoutPicker(b, command=self.on_layout, accent=self.accent)
        self.layout.pack(fill="x", pady=(4, 0))
        self.vstyle = self.layout

        b = self.card(page, "Facecam layout", "Gameplay on top, your face cam below. Draw a box once and it is remembered.")
        self.face_card = b.card
        r = self.row(b)
        self.split = self.field(r, "Gameplay height (% of screen)", "58", inline=True)
        self.zoom = self.field(r, "Face zoom (smaller = closer)", "2.2", inline=True)
        self.face_box = self.field(b, "Facecam area: x, y, width, height in %  (blank = find the face automatically)")
        if FACE_FILE.is_file():
            self.face_box.insert(0, FACE_FILE.read_text(encoding="utf-8").strip())
        self.button(b, "Select facecam area...", self.pick_facecam, "primary", width=210).pack(anchor="w")

        b = self.card(page, "Captions", "Big bold words like popular Shorts, or small subtitle lines.")
        self.captions = self.toggle(b, "Add captions", on=True)
        r = self.row(b)
        self.cstyle = self.pick(r, "Caption style", ["Big bold words (Shorts style)", "Small subtitle lines"],
                                "Big bold words (Shorts style)", inline=True)
        self.lang = self.pick(r, "Speech language", list(LANGS), "Auto-detect", inline=True)
        r = self.row(b)
        self.model = self.pick(r, "Accuracy (bigger = slower)", ["tiny", "base", "small", "medium"], "small",
                               inline=True)
        self.speech_dev = self.pick(r, "Speech reading runs on", list(SPEECH_DEVICES),
                                    "Auto (NVIDIA GPU if it works)", inline=True)
        self.gpu_btn = self.job_button(b, "Test GPU speech", self.start_gpu_test, width=160)
        self.gpu_btn.pack(anchor="w")

    def build_titles(self, page):
        b = self.card(page, "AI writer", "The AI watches each clip and writes the title, description, tags and hashtags.")
        self.ai = self.seg(b, list(AI_CHOICES), "Off", self.on_ai)
        self.ai.pack(fill="x", pady=(0, 8))
        self.ai_hint = self.label(b, "", 12, color=MUTED, wrap=720)
        self.ai_hint.pack(anchor="w", pady=(0, 12))
        self.ai_btn = self.job_button(b, "Test AI connection", self.start_ai_test, width=180)
        self.ai_btn.pack(anchor="w")
        self.ai_card_outer = b.card

        self.ai_extra = ctk.CTkFrame(page, fg_color="transparent")
        self.ai_extra.pack(fill="x")
        m = self.card(self.ai_extra, "AI model",
                      "Auto picks a fast model and switches by itself if one is busy. Choose a stronger "
                      "model if your key allows it. If it is busy, the app falls back automatically.")
        holder = self._holder(m, "Model", False)
        self.ai_model = ctk.CTkComboBox(
            holder, values=[AUTO_MODEL], height=36, corner_radius=9, fg_color=INPUT, border_color=LINE,
            border_width=1, button_color=CARD2, button_hover_color=LINE, text_color=TXT,
            dropdown_fg_color=CARD, dropdown_hover_color=LINE, dropdown_text_color=TXT,
            font=self.f(13), dropdown_font=self.f(13))
        self.ai_model.set(AUTO_MODEL)
        self.ai_model.pack(fill="x")
        self.model_hint = self.label(m, "", 12, color=MUTED, wrap=720)
        self.model_hint.pack(anchor="w", pady=(0, 10))
        self.refresh_models_btn = self.button(m, "Refresh model list", self.refresh_models, "ghost", width=180)
        self.refresh_models_btn.pack(anchor="w")

        self.gemini_only = ctk.CTkFrame(self.ai_extra, fg_color="transparent")
        self.gemini_only.pack(fill="x")
        k = self.card(self.gemini_only, "Gemini API key",
                      "Paste a key from aistudio.google.com. It is saved in ai_key.txt next to the app. "
                      "Never share that file.")
        self.api_key = ctk.CTkEntry(k, height=36, corner_radius=9, fg_color=INPUT, border_color=LINE,
                                    border_width=1, text_color=TXT, show="•", font=self.f(13),
                                    placeholder_text="Paste your key here", placeholder_text_color=DIM)
        self.api_key.pack(fill="x", pady=(0, 10))
        r = self.row(k)
        self.button(r, "Save key", self.save_key, "primary", width=110).pack(side="left")
        self.button(r, "Get a key", lambda: self.open_url("https://aistudio.google.com/apikey"),
                    "ghost", width=110).pack(side="left", padx=8)
        self.key_status = self.label(k, "", 12, "bold", wrap=700)
        self.key_status.pack(anchor="w", pady=(10, 0))

        pro = self.card(self.gemini_only, "Gemini API setup",
                        "Use an API key from your own Google AI Studio project.")
        for text in ("1.  Open AI Studio and choose your project.",
                     "2.  Create an API key, paste it above and press Save key.",
                     "3.  Press Refresh model list and choose Auto or an available model.",
                     "4.  Press Test AI connection to verify your setup."):
            self.label(pro, text, 13, wrap=720).pack(anchor="w", pady=2)
        self.label(pro, "Check your project's current quotas, pricing and billing settings in AI Studio. "
                        "Subscription benefits and promotional credits depend on account eligibility.",
                   12, color=MUTED, wrap=720).pack(anchor="w", pady=(10, 12))
        r = self.row(pro)
        for text, url in (("Open AI Studio", "https://aistudio.google.com/apikey"),
                          ("Billing and credits", "https://aistudio.google.com/billing"),
                          ("Usage settings", "https://aistudio.google.com/spend")):
            self.button(r, text, lambda u=url: self.open_url(u), "ghost", width=160).pack(
                side="left", padx=(0, 8))

        b = self.card(page, "Titles and tags")
        self.title_entry = self.field(b, "Title for every clip (use {n} for the clip number)", "Stream highlight",
                                      hint="Used when the AI is off, and as the channel name for credit.")
        self.auto_metadata = self.toggle(b, "Make a hook from the clip's speech",
                                         "When AI is off, use the first spoken line as the title.", on=False)
        r = self.row(b)
        self.game = self.field(r, "Game or topic", inline=True, placeholder="e.g. GTA 6")
        self.credit = self.field(r, "Creator / source credit", inline=True)
        r = self.row(b)
        self.tags = self.field(r, "Tags (comma separated, blank = automatic)", inline=True)
        self.hashtags = self.field(r, "Hashtags (up to 3, blank = automatic)", inline=True)

        b = self.card(page, "Description and links")
        self.description = self.field(b, "Description / call to action (optional)")
        self.playlist = self.field(b, "Existing YouTube playlist ID (optional)")
        self.thumbnail, _ = self.file_field(b, "Your own thumbnail (optional)",
                                            [("Images", "*.jpg *.jpeg *.png *.webp"), ("All files", "*.*")])

    def build_upload(self, page):
        b = self.card(page, "Publishing")
        self.upload = self.toggle(b, "Upload clips to YouTube automatically", on=True)
        self.review = self.toggle(b, "Review clips before they upload",
                                  "Makes the clips and their titles, then opens the Library so you can "
                                  "edit and choose what goes out.", on=False)
        self.privacy = self.pick(b, "Visibility (YouTube keeps new API projects private until approved)",
                                 ["private", "unlisted", "public"], "private")
        self.made_for_kids = self.toggle(b, "This content is made for kids", on=False)

        b = self.card(page, "Schedule", "Optional. Clips are spaced out so you do not post everything at once.")
        r = self.row(b)
        self.publish_at = self.field(r, "First publish time", inline=True,
                                     placeholder="2026-11-30T19:00:00+05:30")
        self.publish_gap = self.field(r, "Minutes between clips", "180", inline=True)

        b = self.card(page, "Clean-up")
        self.delete_after = self.toggle(b, "Save space: delete each clip after it uploads",
                                        "Clips leave this PC as soon as they are on YouTube. Clips that are "
                                        "still waiting are kept until they upload.", on=False)
        r = self.row(b)
        self.keep_up = self.field(r, "Uploaded clips to keep on this PC", inline=True,
                                  hint="Blank = keep all, 0 = delete after upload, 1 = newest only")
        self.keep_days = self.field(r, "Delete clips older than (days)", "0", inline=True,
                                    hint="0 = never")

        b = self.card(page, "Waiting uploads",
                      "If YouTube says the daily limit is reached, clips wait here and upload by themselves.")
        self.queue_label = self.label(b, "", 13, "bold", wrap=700)
        self.queue_label.pack(anchor="w", pady=(0, 10))
        self.retry_hours = self.field(b, "Retry every (hours) when the limit is reached", "6")
        self.keep_retrying = self.toggle(b, "Keep retrying until all are uploaded",
                                         "Leave the window open. Stop is always safe.", on=False)
        self.retry_btn = self.job_button(b, "Upload waiting clips now", self.start_retry, "primary", width=210)
        self.retry_btn.pack(anchor="w")
        self.history_label = self.label(b, "", 12, color=MUTED, wrap=700)
        self.history_label.pack(anchor="w", pady=(12, 0))

    def build_library(self, page):
        bar = ctk.CTkFrame(page, fg_color="transparent")
        bar.pack(fill="x", pady=(0, 12))
        self.button(bar, "Refresh", self.refresh_library, "ghost", width=90).pack(side="left")
        self.button(bar, "Select all", lambda: self.lib_select_all(True), "ghost", width=100).pack(
            side="left", padx=8)
        self.button(bar, "Select none", lambda: self.lib_select_all(False), "ghost", width=110).pack(side="left")
        self.lib_upload_btn = self.job_button(bar, "Upload selected", self.upload_selected, "primary", width=160)
        self.lib_upload_btn.pack(side="right")
        self.button(bar, "Delete selected", self.delete_selected, "danger", width=140).pack(side="right", padx=8)
        cols = ctk.CTkFrame(page, fg_color="transparent")
        cols.pack(fill="x")
        cols.columnconfigure(0, weight=3, uniform="lib")
        cols.columnconfigure(1, weight=2, uniform="lib")
        left = ctk.CTkFrame(cols, fg_color=CARD, corner_radius=16, border_width=1, border_color=LINE)
        left.grid(row=0, column=0, sticky="new", padx=(0, 7))
        self.lib_count = self.label(left, "", 12, color=MUTED)
        self.lib_count.pack(anchor="w", padx=18, pady=(14, 6))
        self.lib_list = ctk.CTkFrame(left, fg_color="transparent")
        self.lib_list.pack(fill="x", padx=10, pady=(0, 12))
        right = ctk.CTkFrame(cols, fg_color="transparent")
        right.grid(row=0, column=1, sticky="new", padx=(7, 0))
        e = self.card(right, "Selected clip")
        self.lib_name = self.label(e, "Click a clip on the left to edit its title.", 12, color=MUTED, wrap=300)
        self.lib_name.pack(anchor="w", pady=(0, 8))
        self.lib_title = self.field(e, "Title")
        self.lib_count_label = self.label(e, "", 11, color=DIM)
        self.lib_count_label.pack(anchor="e", pady=(0, 6))
        self.lib_title.bind("<KeyRelease>", lambda ev: self.lib_update_count())
        self.label(e, "Description", 12, color=MUTED).pack(anchor="w", pady=(0, 4))
        self.lib_desc = ctk.CTkTextbox(e, height=130, fg_color=INPUT, border_color=LINE, border_width=1,
                                       corner_radius=9, text_color=TXT, font=self.f(13))
        self.lib_desc.pack(fill="x", pady=(0, 10))
        self.lib_tags = self.field(e, "Tags (comma separated)")
        r = self.row(e)
        self.button(r, "Save changes", self.lib_save, "primary", width=130).pack(side="left")
        self.button(r, "Play clip", self.lib_play, "ghost", width=100).pack(side="left", padx=8)

    def build_coach(self, page):
        b = self.card(page, "Channel coach",
                      "Reads your YouTube numbers and tells you what to post and when. Needs a few "
                      "videos that are at least 4 days old.")
        self.niche = self.field(b, "About your channel (optional)",
                                placeholder="e.g. GTA 6 Hinglish gamer, viewers 16-24 in India")
        r = self.row(b)
        self.coach_btn = self.job_button(r, "Analyse my channel", self.start_coach, "primary", width=190)
        self.coach_btn.pack(side="left")
        self.button(r, "Open report file", self.open_report, "ghost", width=150).pack(side="left", padx=8)
        self.coach_label = self.label(b, "", 12, color=MUTED, wrap=700)
        self.coach_label.pack(anchor="w", pady=(10, 0))
        b = self.card(page, "Latest report")
        self.coach_view = ctk.CTkTextbox(b, height=470, fg_color=INPUT, border_color=LINE, border_width=1,
                                         corner_radius=12, text_color=TXT, font=self.f(13), wrap="word")
        self.coach_view.pack(fill="x")

    def build_settings(self, page):
        b = self.card(page, "Look", "Pick the accent colour of the app.")
        r = ctk.CTkFrame(b, fg_color="transparent")
        r.pack(anchor="w")
        for name, color in ACCENTS.items():
            sw = ctk.CTkButton(r, text="", width=44, height=44, corner_radius=22, fg_color=color,
                               hover_color=shade(color, .85), border_width=3, border_color=CARD,
                               command=lambda n=name: self.set_accent(n))
            sw.pack(side="left", padx=(0, 12))
            self.swatch_btns[name] = sw
        b = self.card(page, "Folders")
        self.out = self.field(b, "Save clips in this folder", "clips")
        self.buffer = self.field(b, "Temporary recording folder (a drive with lots of space)",
                                 str(HERE / "HighlightClipperBuffer"))
        b = self.card(page, "Performance and alerts")
        self.gpu = self.toggle(b, "Use the NVIDIA GPU for video encoding", "Much faster clip rendering.", on=True)
        self.sound = self.toggle(b, "Play a sound when a job finishes", on=True)
        b = self.card(page, "Your settings", "Everything is saved automatically when you start a job or close the window.")
        r = self.row(b)
        self.button(r, "Reset all settings", self.reset_settings, "danger", width=170).pack(side="left")
        self.button(r, "Open app folder", lambda: self.open_path(HERE), "ghost", width=160).pack(
            side="left", padx=8)

    # ======================= behaviour =======================
    def on_mode(self, mode):
        live, link = mode == "Live stream", mode == "Video link"
        self.source.delete(0, "end")
        try:
            self.source._activate_placeholder()
        except Exception:
            pass
        self.src_label.configure(text="Live stream link (YouTube, Twitch or Kick)" if live
                                 else "Video link (YouTube, Twitch or Kick)" if link else "Video file")
        self.source.configure(placeholder_text="Paste a link" if (live or link)
                              else "Choose a recording, or paste a link")
        self.src_browse.configure(state="disabled" if (live or link) else "normal")
        for card in (self.live_box.card, self.video_box.card, self.link_box.card):
            card.pack_forget()
        if live:
            self.live_box.card.pack(fill="x", padx=2, pady=(0, 14), after=self.len_card)
        else:
            self.video_box.card.pack(fill="x", padx=2, pady=(0, 14), after=self.len_card)
            if link:
                self.link_box.card.pack(fill="x", padx=2, pady=(0, 14), after=self.len_card)

    def on_layout(self, _label=None):
        if VSTYLES[self.vstyle.get()] == "facecam":
            self.face_card.pack(fill="x", padx=2, pady=(0, 14), after=self.layout_card)
        else:
            self.face_card.pack_forget()

    def on_ai(self, _value=None):
        provider = AI_CHOICES[self.ai.get()]
        self.ai_hint.configure(text=AI_HINTS[provider])
        if provider == "none":
            self.ai_extra.pack_forget()
        else:
            self.ai_extra.pack(fill="x", after=self.ai_card_outer)
            self.refresh_models_btn.configure(state="normal" if provider == "gemini" else "disabled")
            self.model_hint.configure(text=(
                "Models your key can use appear in the list after you press Refresh." if provider == "gemini"
                else "Type the name of an Ollama model, for example qwen2.5vl:7b."))
        if provider == "gemini":
            self.gemini_only.pack(fill="x")
            self.refresh_key_status()
        else:
            self.gemini_only.pack_forget()

    # ---------- Gemini key and model ----------
    def open_url(self, url):
        try:
            webbrowser.open(url)
        except Exception:
            messagebox.showinfo("Open", f"Open this in your browser:\n{url}")

    def refresh_key_status(self):
        key = read_key("ai_key.txt")
        if not key:
            self.key_status.configure(text="No key saved yet.", text_color=WARN)
        else:
            masked = f"{key[:4]}…{key[-4:]}" if len(key) > 10 else "saved"
            same = key == read_key("youtube_api_key.txt")
            self.key_status.configure(
                text=f"Key saved ({masked})." + ("  Warning: youtube_api_key.txt has the same key." if same else ""),
                text_color=WARN if same else OK)

    def save_key(self):
        key = self.api_key.get().strip().strip("\"'").replace(" ", "")
        if len(key) < 20 or any(c in key for c in "\r\n\t"):
            messagebox.showerror("Gemini key", "That does not look like a key. Copy the whole key from "
                                 "aistudio.google.com (no spaces) and try again.")
            return
        try:
            (HERE / "ai_key.txt").write_text(key, encoding="utf-8")
        except OSError as err:
            messagebox.showerror("Gemini key", f"Could not save the key: {err}")
            return
        self.api_key.delete(0, "end")
        self.refresh_key_status()
        self.status.configure(text="Gemini key saved. Press 'Test AI connection' to check it.", text_color=OK)

    def model_value(self):
        text = self.ai_model.get().strip()
        return "" if not text or text == AUTO_MODEL else text

    def refresh_models(self):
        if not ENGINE.is_file():
            return
        self.model_hint.configure(text="Loading the models your key can use...", text_color=MUTED)
        self.refresh_models_btn.configure(state="disabled")

        def work():
            try:
                out = subprocess.run(
                    [PYTHON, "-u", str(ENGINE), "--list-models", "--no-ask", "--ai", "gemini"],
                    cwd=ENGINE.parent, capture_output=True, text=True, encoding="utf-8", errors="replace",
                    timeout=60, creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0)).stdout
            except Exception as err:
                out = f"Could not load the list: {err}"
            m = re.search(r"^MODELS_JSON=(\[.*\])\s*$", out or "", re.M)
            models = json.loads(m.group(1)) if m else None
            self.ui_calls.put(lambda: self._models_done(models, out))
        threading.Thread(target=work, daemon=True).start()

    def _models_done(self, models, out):
        self.refresh_models_btn.configure(state="normal")
        if models:
            self.ai_model.configure(values=[AUTO_MODEL] + models)
            self.model_hint.configure(text=f"Found {len(models)} models for your key. Pick one from the list "
                                           "above. 'Test AI connection' checks that it works.", text_color=OK)
        else:
            first = (out or "No answer.").strip().splitlines()[0] if (out or "").strip() else "No answer."
            self.model_hint.configure(text=first[:200], text_color=BAD)

    # ---------- facecam area picker ----------
    @staticmethod
    def grab_frame(src, dest):
        """Save one picture (scaled to 540 px high) from a video or image file."""
        for seek in (60, 10, 0):  # a moment into the video; fall back for short files and images
            dest.unlink(missing_ok=True)
            cmd = ["ffmpeg", "-y", "-v", "error"] + (["-ss", str(seek)] if seek else []) + [
                "-i", src, "-frames:v", "1", "-vf", "scale=-2:540", str(dest)]
            try:
                subprocess.run(cmd, capture_output=True, timeout=90,
                               creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
            except Exception:
                pass
            if dest.is_file() and dest.stat().st_size > 0:
                return True
        return False

    @staticmethod
    def box_from_rect(x0, y0, x1, y1, w, h):
        """Dragged rectangle (pixels) -> 'x,y,width,height' in percent, or None if too small."""
        x0, x1 = sorted((max(0, min(x0, w)), max(0, min(x1, w))))
        y0, y1 = sorted((max(0, min(y0, h)), max(0, min(y1, h))))
        if (x1 - x0) < 0.04 * w or (y1 - y0) < 0.04 * h:
            return None
        return f"{x0 / w * 100:.1f},{y0 / h * 100:.1f},{(x1 - x0) / w * 100:.1f},{(y1 - y0) / h * 100:.1f}"

    def pick_facecam(self):
        src = self.source.get().strip().strip('"')
        if self.mode.get() == "Live stream" or not Path(src).is_file():
            src = filedialog.askopenfilename(
                title="Choose a video or a screenshot of your stream",
                filetypes=[("Video or image", "*.mp4 *.mkv *.mov *.webm *.ts *.png *.jpg *.jpeg *.webp"),
                           ("All files", "*.*")])
            if not src:
                return
        frame = Path(tempfile.gettempdir()) / "hc_facecam_frame.png"
        if not self.grab_frame(src, frame):
            messagebox.showerror("Facecam area", "Could not read a picture from that file. "
                                 "Is FFmpeg installed?")
            return
        try:
            photo = tk.PhotoImage(file=str(frame))
        except tk.TclError:
            messagebox.showerror("Facecam area", "Could not show the picture.")
            return
        w, h = photo.width(), photo.height()
        win = ctk.CTkToplevel(self)
        win.title("Select facecam area")
        win.configure(fg_color=BG)
        win.transient(self)
        self.label(win, "Drag a box around your face cam, then press 'Use this area'.", 14, "bold").pack(
            padx=18, pady=(16, 8))
        canvas = tk.Canvas(win, width=w, height=h, highlightthickness=0, cursor="crosshair", bg="black")
        canvas.pack(padx=18)
        canvas.create_image(0, 0, anchor="nw", image=photo)
        canvas.photo = photo  # keep the picture alive
        st = {"start": None, "rect": None, "end": None}
        status = self.label(win, "", 12, color=MUTED)
        status.pack(pady=(8, 0))

        def press(e):
            st["start"], st["end"] = (e.x, e.y), (e.x, e.y)
            if st["rect"]:
                canvas.delete(st["rect"])
            st["rect"] = canvas.create_rectangle(e.x, e.y, e.x, e.y, outline=self.accent, width=3)

        def drag(e):
            if st["start"]:
                st["end"] = (max(0, min(e.x, w)), max(0, min(e.y, h)))
                canvas.coords(st["rect"], *st["start"], *st["end"])
                box = self.box_from_rect(*st["start"], *st["end"], w, h)
                status.configure(text=f"Area: {box} %" if box else "Keep dragging...")

        def use():
            box = self.box_from_rect(*(st["start"] or (0, 0)), *(st["end"] or (0, 0)), w, h)
            if not box:
                messagebox.showinfo("Facecam area", "Drag a box around your face cam first.", parent=win)
                return
            self.face_box.delete(0, "end")
            self.face_box.insert(0, box)
            try:
                FACE_FILE.write_text(box, encoding="utf-8")
            except OSError:
                pass
            self.vertical.select()
            self.vstyle.set("Gameplay on top + face below (gaming with facecam)")
            self.on_layout()
            win.destroy()

        def clear():
            self.face_box.delete(0, "end")
            FACE_FILE.unlink(missing_ok=True)
            win.destroy()

        canvas.bind("<ButtonPress-1>", press)
        canvas.bind("<B1-Motion>", drag)
        row = ctk.CTkFrame(win, fg_color="transparent")
        row.pack(pady=14)
        self.button(row, "Use this area", use, "primary", width=140).pack(side="left", padx=6)
        self.button(row, "Auto-detect instead", clear, "ghost", width=170).pack(side="left", padx=6)
        self.button(row, "Cancel", win.destroy, "ghost", width=100).pack(side="left", padx=6)
        win.after(200, lambda: (win.lift(), win.focus_force()))

    # ---------- building the commands ----------
    @staticmethod
    def num(entry, name):
        text = entry.get().strip()
        if not text.isdigit() or int(text) < 1:
            raise ValueError(f"'{name}' must be a whole number.")
        return int(text)

    @staticmethod
    def nonnegative_num(entry, name):
        text = entry.get().strip()
        if not text.isdigit():
            raise ValueError(f"'{name}' must be a whole number of zero or more.")
        return int(text)

    def build_command(self):
        live, link = self.mode.get() == "Live stream", self.mode.get() == "Video link"
        src = self.source.get().strip().strip('"')
        if not src:
            raise ValueError("Paste the live stream link first." if live else
                             "Paste the video link first." if link else "Choose a video file first.")
        if (live or link) and not src.lower().startswith(("http://", "https://")):
            raise ValueError("A link must start with http:// or https://")
        if not live and not link and not Path(src).is_file():
            raise ValueError("That video file was not found.")
        cmd = [PYTHON, "-u", str(ENGINE)]
        cmd += (["--no-ask", "--live", src] if live else ["--no-ask", "--url", src] if link
                else [src, "--no-ask"])
        cmd += ["--out", self.out.get().strip() or "clips",
                "--min-len", str(self.num(self.min_len, "Shortest clip")),
                "--max-len", str(self.num(self.max_len, "Longest clip"))]
        if live:
            cmd += ["--sensitivity", str(SENS[self.sens.get()])]
        else:
            if link:
                cmd += ["--max-height", str(QUALITY[self.quality.get()])]
            cmd += ["--top", str(self.num(self.top, "How many clips"))]
            cmd.append("--smart-pick" if self.smart.get() else "--no-smart-pick")
            if self.auto_len.get():
                cmd.append("--auto-length")
            else:
                cmd += ["--no-auto-length", "--length", str(self.num(self.fixed, "Clip length"))]
            chat = self.chat.get().strip().strip('"')
            if chat:
                if not Path(chat).is_file():
                    raise ValueError("That chat file was not found.")
                cmd += ["--chat", chat]
        if self.vertical.get():
            cmd += ["--vertical", VSTYLES[self.vstyle.get()]]
            try:
                zoom = float(self.zoom.get().strip().replace(",", "."))
            except ValueError:
                raise ValueError("'Face zoom' must be a number like 2.2.")
            cmd += ["--split", str(self.num(self.split, "Gameplay height")),
                    "--face-zoom", str(zoom)]
            box = self.face_box.get().strip()
            if box and VSTYLES[self.vstyle.get()] == "facecam":
                if len([v for v in re.split(r"[,\s;]+", box.replace("%", "")) if v]) != 4:
                    raise ValueError("'Facecam area' must be four numbers: x,y,width,height "
                                     "(use the Select facecam area button).")
                cmd += ["--face-box", box]
        if self.captions.get():
            cmd += ["--captions", "--model", self.model.get(),
                    "--caption-style", "1" if self.cstyle.get().startswith("Big") else "2"]
            if LANGS[self.lang.get()]:
                cmd += ["--language", LANGS[self.lang.get()]]
        else:
            cmd.append("--no-captions")
            if AI_CHOICES[self.ai.get()] != "none":  # AI reads the speech for titles and tags
                cmd += ["--model", self.model.get()]
                if LANGS[self.lang.get()]:
                    cmd += ["--language", LANGS[self.lang.get()]]
        cmd.append("--gpu" if self.gpu.get() else "--no-gpu")
        if self.buffer.get().strip():
            cmd += ["--buffer-dir", self.buffer.get().strip().strip('"')]
        cmd += ["--ai", AI_CHOICES[self.ai.get()]]
        if AI_CHOICES[self.ai.get()] != "none" and self.model_value():
            cmd += ["--ai-model", self.model_value()]
        title = self.title_entry.get().strip()
        if title:
            cmd += ["--title", title]
        if self.auto_metadata.get():
            cmd.append("--auto-metadata")
        for flag, entry in [("--game", self.game), ("--tags", self.tags), ("--hashtags", self.hashtags),
                            ("--description", self.description), ("--credit", self.credit),
                            ("--playlist-id", self.playlist), ("--thumbnail", self.thumbnail),
                            ("--publish-at", self.publish_at)]:
            value = entry.get().strip().strip('"')
            if value:
                cmd += [flag, value]
        cmd += ["--publish-gap", str(self.nonnegative_num(
            self.publish_gap, "Minutes between scheduled clips"))]
        if self.made_for_kids.get():
            cmd.append("--made-for-kids")
        days = self.keep_days.get().strip()
        if not days.isdigit():
            raise ValueError("'Delete clips older than' must be a whole number (0 = never).")
        cmd += ["--keep-days", days]
        keep = "0" if self.delete_after.get() else self.keep_up.get().strip()
        if keep:
            if not keep.isdigit():
                raise ValueError("'Uploaded clips to keep' must be a whole number, or empty.")
            cmd += ["--keep-uploaded", keep]
        cmd += ["--retry-hours", self.retry_hours_value()]
        cmd += ["--speech-device", SPEECH_DEVICES[self.speech_dev.get()]]
        cmd += (["--upload", "--privacy", self.privacy.get()]
                if self.upload.get() and not self.review.get() else ["--no-upload"])
        return cmd, live

    def retry_hours_value(self):
        hours = self.retry_hours.get().strip() or "6"
        try:
            if float(hours) <= 0:
                raise ValueError
        except ValueError:
            raise ValueError("'Retry every (hours)' must be a number above 0, for example 6.")
        return hours

    def retry_command(self):
        cmd = [PYTHON, "-u", str(ENGINE), "--retry-uploads", "--no-ask",
               "--retry-hours", self.retry_hours_value()]
        if self.keep_retrying.get():
            cmd.append("--retry-wait")
        return cmd

    def coach_command(self):
        cmd = [PYTHON, "-u", str(ENGINE), "--coach", "--no-ask", "--ai", AI_CHOICES[self.ai.get()]]
        if AI_CHOICES[self.ai.get()] != "none" and self.model_value():
            cmd += ["--ai-model", self.model_value()]
        for flag, entry in (("--game", self.game), ("--niche", self.niche)):
            if entry.get().strip():
                cmd += [flag, entry.get().strip()]
        return cmd

    def ai_test_command(self):
        cmd = [PYTHON, "-u", str(ENGINE), "--check-ai", "--no-ask", "--ai", AI_CHOICES[self.ai.get()]]
        if AI_CHOICES[self.ai.get()] != "none" and self.model_value():
            cmd += ["--ai-model", self.model_value()]
        return cmd

    def _engine_ok(self):
        if not ENGINE.is_file():
            messagebox.showerror("Missing file", "Keep clipper_gui.py in the same folder as highlight_clipper.py.")
            return False
        return not self.proc

    def start_gpu_test(self):
        if self._engine_ok():
            self.live_run, self.review_run = False, False
            self.launch([PYTHON, "-u", str(ENGINE), "--check-gpu", "--no-ask"])

    def start_ai_test(self):
        if self._engine_ok():
            self.live_run, self.review_run = False, False
            self.launch(self.ai_test_command())

    def start_coach(self):
        if self._engine_ok():
            self.live_run, self.review_run = False, False
            self.launch(self.coach_command())

    def start_retry(self):
        if not self._engine_ok():
            return
        try:
            cmd = self.retry_command()
        except ValueError as err:
            messagebox.showerror("Check your settings", str(err))
            return
        self.live_run, self.review_run = bool(self.keep_retrying.get()), False
        self.launch(cmd)

    def start(self):
        if not self._engine_ok():
            return
        try:
            cmd, self.live_run = self.build_command()
        except ValueError as err:
            messagebox.showerror("Check your settings", str(err))
            return
        self.review_run = bool(self.review.get() and self.upload.get())
        self.save_settings()
        self.launch(cmd)

    # ---------- running a job ----------
    def set_busy(self, busy):
        state = "disabled" if busy else "normal"
        self.start_btn.configure(state=state)
        self.home_start.configure(state=state)
        for b in self.job_buttons:
            b.configure(state=state)
        self.stop_btn.configure(state="normal" if busy else "disabled")
        self.chip_state()

    def launch(self, cmd):
        self.stop_file.unlink(missing_ok=True)
        self.log.configure(state="normal")
        self.log.delete("1.0", "end")
        self.log.configure(state="disabled")
        self.stats = {"found": 0, "made": 0, "uploaded": 0, "queued": 0}
        self.run_started = time.time()
        env = dict(os.environ, PYTHONIOENCODING="utf-8", PYTHONUTF8="1",
                   HC_STOP_FILE=str(self.stop_file), HF_HUB_DISABLE_SYMLINKS_WARNING="1")
        self.proc = subprocess.Popen(
            cmd, cwd=ENGINE.parent, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
            text=True, encoding="utf-8", errors="replace", env=env,
            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
        threading.Thread(target=self.read, args=(self.proc,), daemon=True).start()
        self.set_busy(True)
        if not self.log_visible:
            self.toggle_log()
        self.progress.configure(mode="indeterminate")
        self.progress.start()
        self.status.configure(text="Working...", text_color=TXT)

    def read(self, proc):
        for line in proc.stdout:
            self.lines.put(line.rstrip("\r\n"))
        proc.wait()
        self.lines.put(None)

    @staticmethod
    def classify(text):
        t = text.lower()
        if "traceback" in t or "error" in t or "failed" in t or "could not" in t or "not uploaded" in t:
            return "err"
        if ("uploaded to youtube" in t or t.startswith("queue: uploaded") or "works" in t
                or t.startswith("done!") or t.startswith("saved:") or t.startswith("all waiting")):
            return "ok"
        if ("unavailable" in t or "postponed" in t or "queued" in t or t.startswith("warning")
                or "resting" in t or "paused" in t or "not enough" in t):
            return "warn"
        if (t.startswith("ai ") or "ai title" in t or "ai tags" in t or t.startswith("queue:")
                or "smart picking" in t or t.startswith("loading") or t.startswith("found ")):
            return "info"
        if text.lstrip().startswith("("):
            return "dim"
        return None

    def handle_line(self, line):
        text = line.strip()
        if not text:
            return
        if text.startswith("Watching |"):
            self.status.configure(text=text, text_color=TXT)
            return
        m = re.match(r"upload\s+(\d+)%", text)
        if m:
            self.status.configure(text=f"Uploading to YouTube...  {m.group(1)}%", text_color=TXT)
            return
        m = re.search(r"Found (\d+) highlights", text)
        if m:
            self.stats["found"] = int(m.group(1))
            self.progress.stop()
            self.progress.configure(mode="determinate")
            self.progress.set(0)
        if re.match(r"\d+\.\s+\d\dh\d\dm\d\ds\s+score", text):
            self.stats["made"] = self.stats.get("made", 0) + 1
            if self.stats.get("found"):
                self.progress.set(max(0, (self.stats["made"] - 0.5) / self.stats["found"]))
        if "Uploaded to YouTube" in text or text.startswith("Queue: uploaded"):
            self.stats["uploaded"] = self.stats.get("uploaded", 0) + 1
        if "saved and queued" in text or text.startswith("Queued for later"):
            self.stats["queued"] = self.stats.get("queued", 0) + 1
        tag = self.classify(text)
        self.log.configure(state="normal")
        if tag:
            self.log.insert("end", line + "\n", tag)
        else:
            self.log.insert("end", line + "\n")
        self.log.see("end")
        self.log.configure(state="disabled")
        self.status.configure(text=text[:140], text_color=BAD if tag == "err" else TXT)

    def poll(self):
        try:
            while True:
                self.ui_calls.get_nowait()()
        except queue.Empty:
            pass
        try:
            while True:
                line = self.lines.get_nowait()
                if line is None:
                    self.finished()
                    continue
                self.handle_line(line)
        except queue.Empty:
            pass
        self.after(150, self.poll)

    def finished(self):
        code = self.proc.returncode if self.proc else 0
        self.proc = None
        self.progress.stop()
        self.progress.configure(mode="determinate")
        self.progress.set(1 if code == 0 else 0)
        self.set_busy(False)
        s = self.stats
        secs = int(time.time() - self.run_started)
        took = f"{secs // 60}m {secs % 60:02d}s" if secs >= 60 else f"{secs}s"
        if s.get("found") or s.get("made"):
            self.last_run = (f"{s.get('found', 0)} moments found, {s.get('made', 0)} clips made, "
                             f"{s.get('uploaded', 0)} uploaded, {s.get('queued', 0)} queued. "
                             f"Took {took}.  ({datetime.datetime.now().strftime('%d %b %H:%M')})")
        elif s.get("uploaded"):
            self.last_run = (f"{s['uploaded']} waiting clips uploaded.  "
                             f"({datetime.datetime.now().strftime('%d %b %H:%M')})")
        self.refresh_queue()
        self.refresh_history()
        self.refresh_stats()
        if self.page_name == "coach":
            self.refresh_coach()
        if self.page_name == "library":
            self.refresh_library()
        if code == 0:
            msg = "Finished."
            if self.review_run:
                msg = "Finished. Review your clips, then press 'Upload selected'."
            self.status.configure(text=msg, text_color=OK)
        else:
            self.status.configure(text="Stopped with an error. Read the log.", text_color=BAD)
        self.notify(code == 0)
        if self.review_run and code == 0:
            self.review_run = False
            self.show_page("library")
        self.save_settings()

    def notify(self, ok=True):
        if not self.sound.get():
            return
        try:
            import winsound
            winsound.MessageBeep(winsound.MB_ICONASTERISK if ok else winsound.MB_ICONHAND)
        except Exception:
            self.bell()

    def stop(self):
        if not self.proc:
            return
        if self.live_run:  # polite stop: the engine finishes the clips in progress
            self.stop_file.touch()
            self.stop_btn.configure(state="disabled")
            self.status.configure(text="Stopping... finishing the last clips (can take a minute).")
            self.after(180000, lambda p=self.proc: self.force_stop(p))
        else:
            self.force_stop(self.proc)

    @staticmethod
    def force_stop(proc):
        if proc and proc.poll() is None:
            if os.name == "nt":
                subprocess.run(["taskkill", "/PID", str(proc.pid), "/T", "/F"], capture_output=True)
            else:
                proc.terminate()

    def out_dir(self):
        out = Path(self.out.get().strip() or "clips")
        return out if out.is_absolute() else ENGINE.parent / out

    def open_path(self, path):
        try:
            if hasattr(os, "startfile"):
                os.startfile(str(path))
            else:
                subprocess.Popen(["xdg-open", str(path)])
        except Exception:
            messagebox.showinfo("Open", f"Open this yourself:\n{path}")

    def open_folder(self):
        out = self.out_dir()
        out.mkdir(parents=True, exist_ok=True)
        self.open_path(out)

    def on_close(self):
        self.save_settings()
        self.force_stop(self.proc)
        self.destroy()

    # ======================= status, queue, coach =======================
    def clip_files(self):
        try:
            files = list(self.out_dir().glob("clip_*.mp4"))
            return sorted(files, key=lambda p: p.stat().st_mtime, reverse=True)
        except OSError:
            return []

    def refresh_stats(self):
        hist = load_json(HISTORY_FILE, [])
        today = datetime.date.today()
        n_today = sum(1 for e in hist if datetime.date.fromtimestamp(e.get("time", 0)) == today)
        waiting = len(load_json(QUEUE_FILE, []))
        files = self.clip_files()
        try:
            total = sum(f.stat().st_size for f in files)
        except OSError:
            total = 0
        self.stat_vals["clips"].configure(text=str(len(files)))
        self.stat_labels["clips"].configure(text=f"Clips on this PC  ·  {human_size(total)}")
        self.stat_vals["today"].configure(text=str(n_today))
        self.stat_vals["waiting"].configure(text=str(waiting), text_color=WARN if waiting else TXT)
        if REPORT_FILE.is_file():
            when = datetime.datetime.fromtimestamp(REPORT_FILE.stat().st_mtime).strftime("%d %b")
        else:
            when = "never"
        self.stat_vals["coach"].configure(text=when)
        self.last_run_label.configure(text=self.last_run or "Nothing yet. Press Start to make your first clips.",
                                      text_color=TXT if self.last_run else MUTED)

    def refresh_home(self):
        self.refresh_stats()
        self.refresh_health()

    def refresh_health(self):
        for w in self.health_list.winfo_children():
            w.destroy()
        colors = {"ok": OK, "warn": WARN, "bad": BAD}
        rows = health_checks(self.out.get().strip() or "clips", self.buffer.get().strip())
        for name, state, detail in rows:
            r = ctk.CTkFrame(self.health_list, fg_color="transparent")
            r.pack(fill="x", pady=4)
            self.label(r, "●", 15, color=colors[state]).pack(side="left", padx=(0, 12))
            t = ctk.CTkFrame(r, fg_color="transparent")
            t.pack(side="left", fill="x", expand=True)
            self.label(t, name, 13, "bold").pack(anchor="w")
            self.label(t, detail, 11, color=MUTED, wrap=430).pack(anchor="w")
        return rows

    def refresh_queue(self):
        items = [e for e in load_json(QUEUE_FILE, []) if isinstance(e, dict)]
        if not items:
            self.queue_label.configure(text="No clips are waiting to upload.", text_color=MUTED)
            return
        nxt = min(e.get("next_try", 0) for e in items)
        when = ("now" if nxt <= datetime.datetime.now().timestamp()
                else datetime.datetime.fromtimestamp(nxt).strftime("%d %b %H:%M"))
        ai_n = sum(1 for e in items if e.get("pending_ai"))
        extra = f" ({ai_n} waiting for the AI to write titles)" if ai_n else ""
        self.queue_label.configure(
            text=f"Waiting to upload: {len(items)} clip(s){extra}. Next automatic try: {when}.",
            text_color=WARN)

    def refresh_history(self):
        hist = load_json(HISTORY_FILE, [])
        today = datetime.date.today()
        n_today = sum(1 for e in hist if datetime.date.fromtimestamp(e.get("time", 0)) == today)
        text = f"Uploaded today: {n_today}.  Recent uploads on record: {len(hist)}."
        if hist:
            last = datetime.datetime.fromtimestamp(hist[-1].get("time", 0)).strftime("%d %b %H:%M")
            text += f"  Last one: {last}."
        self.history_label.configure(text=text)

    def queue_tick(self):
        self.refresh_queue()
        self.refresh_history()
        self.refresh_stats()
        self.after(30000, self.queue_tick)

    def refresh_coach(self):
        if REPORT_FILE.is_file():
            when = datetime.datetime.fromtimestamp(REPORT_FILE.stat().st_mtime).strftime("%d %b %H:%M")
            self.coach_label.configure(text=f"Last report: {when}")
            try:
                render_markdown(self.coach_view, REPORT_FILE.read_text(encoding="utf-8"), self.accent)
            except OSError:
                pass
        else:
            self.coach_label.configure(text="No report yet. The first run asks you to allow "
                                            "'View YouTube Analytics reports' in your browser.")
            render_markdown(self.coach_view, "# No report yet\n\nPress **Analyse my channel**. The coach "
                            "needs a few public videos that are at least 4 days old.", self.accent)

    def open_report(self):
        if not REPORT_FILE.is_file():
            messagebox.showinfo("Channel coach", "There is no report yet. Press 'Analyse my channel'.")
        else:
            self.open_path(REPORT_FILE)

    # ======================= library =======================
    def refresh_library(self):
        for w in self.lib_list.winfo_children():
            w.destroy()
        self.lib_rows = []
        files = self.clip_files()[:150]
        queued = {e.get("path"): e for e in load_json(QUEUE_FILE, []) if isinstance(e, dict)}
        done = {e.get("path"): e for e in load_json(HISTORY_FILE, []) if isinstance(e, dict)}
        if not files:
            self.lib_count.configure(text="No clips yet. Make some on the Clip page, then review them here.")
        else:
            self.lib_count.configure(text=f"{len(files)} clip(s) in {self.out_dir()}")
        for p in files:
            note = read_note(p)
            key = str(p.resolve())
            if key in done:
                status, color = "Uploaded", OK
            elif key in queued:
                status, color = ("Waiting for AI" if queued[key].get("pending_ai") else "Waiting"), WARN
            else:
                status, color = "Not uploaded", MUTED
            row = ctk.CTkFrame(self.lib_list, fg_color="transparent", corner_radius=10)
            row.pack(fill="x", pady=2, padx=4)
            var = tk.BooleanVar(value=False)
            cb = ctk.CTkCheckBox(row, text="", variable=var, width=26, checkbox_width=20,
                                 checkbox_height=20, corner_radius=6, fg_color=self.accent,
                                 hover_color=shade(self.accent, .85), border_color=DIM)
            cb.pack(side="left", padx=(10, 4), pady=10)
            mid = ctk.CTkFrame(row, fg_color="transparent")
            mid.pack(side="left", fill="x", expand=True)
            t = self.label(mid, note["title"][:64] + ("…" if len(note["title"]) > 64 else ""), 13, "bold")
            t.pack(anchor="w")
            size = p.stat().st_size
            size_text = f"{size / 1e6:.0f} MB" if size >= 1e6 else f"{size / 1e3:.0f} KB"
            when = datetime.datetime.fromtimestamp(p.stat().st_mtime).strftime("%d %b %H:%M")
            sub = self.label(mid, f"{p.name}  ·  {size_text}  ·  {when}", 11, color=DIM)
            sub.pack(anchor="w")
            chip = self.label(row, status, 12, "bold", color=color)
            chip.pack(side="right", padx=14)
            rec = {"path": p, "var": var, "status": status, "row": row}
            self.lib_rows.append(rec)
            for w in (row, mid, t, sub, chip):
                w.bind("<Button-1>", lambda e, r=rec: self.select_clip(r["path"]))
        if self.lib_current:
            self.select_clip(self.lib_current)

    def select_clip(self, path):
        self.lib_current = path
        note = read_note(path)
        for r in self.lib_rows:
            r["row"].configure(fg_color=CARD2 if r["path"] == path else "transparent")
        self.lib_name.configure(text=Path(path).name, text_color=TXT)
        wset(self.lib_title, note["title"])
        self.lib_desc.delete("1.0", "end")
        self.lib_desc.insert("1.0", note["description"])
        wset(self.lib_tags, note["tags"])
        self.lib_update_count()

    def lib_update_count(self):
        n = len(self.lib_title.get())
        self.lib_count_label.configure(text=f"{n}/100", text_color=BAD if n > 100 else DIM)

    def lib_select_all(self, flag):
        for r in self.lib_rows:
            r["var"].set(flag)

    def lib_play(self):
        if self.lib_current:
            self.open_path(self.lib_current)

    def lib_save(self, silent=False):
        if not self.lib_current:
            if not silent:
                messagebox.showinfo("Library", "Click a clip on the left first.")
            return
        title = self.lib_title.get().strip()[:100]
        if not title:
            messagebox.showerror("Library", "The title cannot be empty.")
            return
        desc, tags = self.lib_desc.get("1.0", "end").strip(), self.lib_tags.get().strip()
        note = read_note(self.lib_current)
        write_note(self.lib_current, title, desc, tags, "" if note["publish"] == "immediately" else note["publish"])
        key = str(Path(self.lib_current).resolve())
        if not self.proc:  # keep a waiting copy of this clip in step with your edit
            items = load_json(QUEUE_FILE, [])
            for e in items:
                if e.get("path") == key:
                    e.update(title=title, description=desc, pending_ai=False,
                             tags=[t.strip() for t in tags.split(",") if t.strip()])
            save_json(QUEUE_FILE, items)
        if not silent:
            self.status.configure(text="Saved your changes.", text_color=OK)
            self.refresh_library()

    def upload_selected(self):
        if self.proc:
            return
        sel = [r for r in self.lib_rows if r["var"].get()]
        if not sel:
            messagebox.showinfo("Library", "Tick the clips you want to upload.")
            return
        todo = [r for r in sel if r["status"] != "Uploaded"]
        if not todo:
            messagebox.showinfo("Library", "Those clips are already uploaded.")
            return
        if self.lib_current and any(r["path"] == self.lib_current for r in todo):
            self.lib_save(silent=True)
        base = None
        text = self.publish_at.get().strip()
        if text:
            try:
                base = datetime.datetime.fromisoformat(text)
                if base.tzinfo is None:
                    raise ValueError
            except ValueError:
                messagebox.showerror("Library", "'First publish time' needs a date, time and timezone, "
                                     "like 2026-11-30T19:00:00+05:30. Clear it to upload now.")
                return
        try:
            gap = int(self.publish_gap.get().strip() or "0")
        except ValueError:
            gap = 0
        keep_text = "0" if self.delete_after.get() else self.keep_up.get().strip()
        keep = int(keep_text) if keep_text.isdigit() else None
        items = load_json(QUEUE_FILE, [])
        by_path = {e.get("path"): e for e in items}
        for i, r in enumerate(sorted(todo, key=lambda r: r["path"].stat().st_mtime)):
            note = read_note(r["path"])
            key = str(r["path"].resolve())
            entry = {"path": key, "title": note["title"], "description": note["description"],
                     "tags": [t.strip() for t in note["tags"].split(",") if t.strip()],
                     "privacy": self.privacy.get(), "category": "20",
                     "publish_at": (base + datetime.timedelta(minutes=gap * i)).isoformat() if base else None,
                     "made_for_kids": bool(self.made_for_kids.get()),
                     "playlist_id": self.playlist.get().strip(), "thumbnail": self.thumbnail.get().strip(),
                     "keep": keep, "attempts": 0, "fatal": 0, "queued_at": time.time(),
                     "next_try": 0, "last_error": "", "kind": "manual", "pending_ai": False}
            if key in by_path:
                by_path[key].update(entry)
            else:
                import uuid
                entry["id"] = uuid.uuid4().hex
                items.append(entry)
        save_json(QUEUE_FILE, items)
        self.refresh_queue()
        self.start_retry()

    def delete_selected(self):
        sel = [r for r in self.lib_rows if r["var"].get()]
        if not sel:
            messagebox.showinfo("Library", "Tick the clips you want to delete.")
            return
        if not messagebox.askyesno("Delete clips", f"Delete {len(sel)} clip(s) from this PC?\n"
                                   "This cannot be undone."):
            return
        keys = set()
        for r in sel:
            keys.add(str(r["path"].resolve()))
            for f in (r["path"], r["path"].with_suffix(".txt")):
                try:
                    f.unlink(missing_ok=True)
                except OSError:
                    pass
            if self.lib_current == r["path"]:
                self.lib_current = None
        if not self.proc:
            save_json(QUEUE_FILE, [e for e in load_json(QUEUE_FILE, []) if e.get("path") not in keys])
        self.refresh_library()
        self.refresh_queue()
        self.refresh_stats()

    # ======================= settings, presets =======================
    def collect_settings(self):
        return {k: wget(getattr(self, k)) for k in SETTING_KEYS if getattr(self, k, None) is not None}

    def apply_settings(self, data, preset=False):
        if not preset and "mode" in data:
            wset(self.mode, data["mode"])
        for key, value in data.items():
            if key in ("mode", "source", "accent", "last_run") or (preset and key in NOT_IN_PRESETS):
                continue
            widget = getattr(self, key, None)
            if widget is not None:
                try:
                    wset(widget, value)
                except Exception:
                    pass
        self.on_layout()
        self.on_ai()

    def save_settings(self):
        try:
            data = self.collect_settings()
            data["source"] = self.source.get() if self.mode.get() in ("Video file", "Video link") else ""
            data["accent"], data["last_run"] = self.accent_name, self.last_run
            save_json(SETTINGS_FILE, data)
        except Exception:
            pass

    def load_settings(self):
        data = load_json(SETTINGS_FILE, {})
        if not data:
            self.refresh_swatches()
            return
        self.apply_settings(data)
        src = data.get("source", "")
        if src and ((self.mode.get() == "Video file" and Path(src).is_file())
                    or (self.mode.get() == "Video link" and src.lower().startswith("http"))):
            self.source.insert(0, src)
        self.last_run = data.get("last_run", "")
        if data.get("accent") in ACCENTS:
            self.accent_name, self.accent = data["accent"], ACCENTS[data["accent"]]
            self.apply_accent()
        self.refresh_swatches()

    def reset_settings(self):
        if not messagebox.askyesno("Reset", "Put every setting back to its default?"):
            return
        self.apply_settings(self.defaults)
        self.source.delete(0, "end")
        self.accent_name, self.accent = "Violet", ACCENTS["Violet"]
        self.apply_accent()
        SETTINGS_FILE.unlink(missing_ok=True)

    def refresh_swatches(self):
        for name, sw in self.swatch_btns.items():
            sw.configure(border_color="#ffffff" if name == self.accent_name else CARD)

    def refresh_presets(self, select=None):
        names = sorted(load_json(PRESETS_FILE, {}))
        self.preset_menu.configure(values=["Presets"] + names)
        self.preset_menu.set(select or "Presets")

    def on_preset_pick(self, name):
        if name == "Presets":
            return
        data = load_json(PRESETS_FILE, {}).get(name)
        if data:
            self.apply_settings(data, preset=True)
            self.status.configure(text=f"Preset '{name}' loaded.", text_color=OK)

    def save_preset(self, name):
        name = name.strip()
        if not name:
            return
        data = {k: v for k, v in self.collect_settings().items() if k not in NOT_IN_PRESETS}
        presets = load_json(PRESETS_FILE, {})
        presets[name] = data
        save_json(PRESETS_FILE, presets)
        self.refresh_presets(select=name)
        self.status.configure(text=f"Preset '{name}' saved.", text_color=OK)

    def save_preset_dialog(self):
        dialog = ctk.CTkInputDialog(text="Name for this preset:", title="Save preset")
        name = dialog.get_input()
        if name:
            self.save_preset(name)

    def delete_preset(self):
        name = self.preset_menu.get()
        if name == "Presets":
            return
        if messagebox.askyesno("Delete preset", f"Delete the preset '{name}'?"):
            presets = load_json(PRESETS_FILE, {})
            presets.pop(name, None)
            save_json(PRESETS_FILE, presets)
            self.refresh_presets()


if __name__ == "__main__":
    App().mainloop()
