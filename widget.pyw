# Copyright (c) 2026 TolongLabs. All rights reserved.
# SPDX-License-Identifier: LicenseRef-TolongLabs
# Free to use, change and share for anything that does not sell it or earn money with it.
# Selling it or earning money with it (sales, paid features or services, ads, paid courses,
# use in a paid product) needs written permission from TolongLabs: tolonglabs@gmail.com.
# Terms: https://github.com/TolongLabs/tolong-license (they apply even if LICENSE.md is missing).

"""AI usage strip: six weekly-usage bars docked at the left end of the Windows taskbar.

Click the strip to roll out the ring card (weekly rings + details); click again, click away or Esc to roll it back.
Right-click the strip for Refresh now / Settings / Quit. Data comes from usage.py (beside this file), run inside WSL every 30 minutes
(read-only, spends nothing). Look and sizes follow design-spec.md; font is Inter if Inter.ttf sits beside this file, else Segoe UI.
"""
import ctypes
import json
import math
import os
import random
import subprocess
import sys
import threading
import tkinter as tk
from tkinter import filedialog, messagebox
from ctypes import wintypes
from datetime import datetime
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont, ImageTk

sys.path.insert(0, str(Path(__file__).resolve().parent))
from usage import SETTINGS, load_settings  # noqa: E402

HERE = Path(__file__).resolve().parent
FETCH = ['wsl.exe', '-e', 'bash', '-lc', f"python3 \"$(wslpath -u '{HERE / 'usage.py'}')\""]  # login shell: codex lives on the profile PATH
RETRY_MS = 2 * 60 * 1000
STALE_S = 5 * 60  # opening the card re-checks when numbers are older than this
LAST = HERE / 'last.json'  # last good numbers, so a restart never starts blank
LOG = HERE / 'errors.log'
PLAIN = {'HTTP 429': 'too many checks, will retry', 'HTTP 401': 'logged out', 'HTTP 403': 'logged out or blocked',
         'TimeoutExpired': 'timed out', 'RuntimeError': 'no usage, logged out?', 'FileNotFoundError': 'app missing',
         'URLError': 'no internet', 'CalledProcessError': 'WSL check crashed'}


def plain(reason):
    return PLAIN.get(reason, reason)
KEY = (1, 1, 1)  # window colour made transparent
KEY_HEX = '#010101'
S = 4  # supersampling

HWND_TOPMOST = -1
SWP_NOSIZE = 0x0001
SWP_NOMOVE = 0x0002
SWP_NOACTIVATE = 0x0010
SWP_NOOWNERZORDER = 0x0200

user32 = ctypes.windll.user32
user32.SetWindowPos.argtypes = [
    wintypes.HWND, ctypes.c_void_p, ctypes.c_int, ctypes.c_int,
    ctypes.c_int, ctypes.c_int, wintypes.UINT,
]
user32.SetWindowPos.restype = wintypes.BOOL
user32.GetParent.argtypes = [wintypes.HWND]
user32.GetParent.restype = wintypes.HWND
user32.GetWindow.argtypes = [wintypes.HWND, wintypes.UINT]
user32.GetWindow.restype = wintypes.HWND
user32.SetWindowLongPtrW.argtypes = [wintypes.HWND, ctypes.c_int, ctypes.c_void_p]
user32.SetWindowLongPtrW.restype = ctypes.c_void_p
user32.FindWindowW.restype = wintypes.HWND
try:
    ctypes.windll.shcore.SetProcessDpiAwareness(1)  # draw at real pixels, so text stays sharp at 125%
except (AttributeError, OSError):
    pass
try:
    Z = user32.GetDpiForSystem() / 96
except AttributeError:
    Z = 1.0

# colour sets: main and second account shade for Claude, GPT, Antigravity (in that order)
PALETTES = {
    'classic': ('Classic', '#ff2d55 #ff8caf #0e8c64 #69d796 #2d7dff #6eb9ff'),
    'sunset': ('Sunset', '#ff5a36 #ffa38a #ffb020 #ffd98a #c24dff #e0a3ff'),
    'ocean': ('Ocean', '#14b8a6 #7be0d3 #3b82f6 #93bbfb #9a6bff #cdb4ff'),
    'pastel': ('Pastel', '#ff9aa8 #ffc9d1 #8fd9b0 #c4eed6 #9db8ff #c8d6ff'),
    'safe': ('Colour safe', '#e69f00 #f5cf7a #56b4e9 #a9d8f3 #cc79a7 #e6b5cf'),
}
TOOLS = {'claude': 'Claude', 'codex': 'GPT', 'agy': 'Antigravity'}
TOOL_SLOT = {'claude': 0, 'codex': 2, 'agy': 4}
MAX_SHOWN = 6  # the strip, card and rings have room for six


def hex_rgb(h):
    return tuple(int(h[i:i + 2], 16) for i in (1, 3, 5))


def ring_colours(palette, tool, k):
    """(fill start, fill end, track) for the k-th shown account of a tool (k 0 = main, 1+ = second shade)."""
    start = hex_rgb(PALETTES.get(palette, PALETTES['classic'])[1].split()[TOOL_SLOT[tool] + min(k, 1)])
    return start, lerp(start, (255, 255, 255), 0.3), tuple(round(c * 0.24) for c in start)


def slots(settings, data):
    """Accounts to draw, in settings order: shown, known tool, login folder found."""
    accs, seen, out = accounts(data), {}, []
    for a in settings['accounts']:
        if not a.get('show', True) or a.get('tool') not in TOOL_SLOT or accs.get(a['id'], {}).get('missing'):
            continue
        k = seen.get(a['tool'], 0)
        seen[a['tool']] = k + 1
        out.append({'id': a['id'], 'label': a.get('name') or a['id'],
                    'col': ring_colours(settings.get('colours', 'classic'), a['tool'], k)})
    return out[:MAX_SHOWN]
TASKBAR_BG = (28, 28, 28)


def lerp(a, b, t):
    return tuple(round(x + (y - x) * t) for x, y in zip(a, b))


_fonts = {}


def font(px, bold, u):
    key = (px, bold, u)
    if key not in _fonts:
        try:
            f = ImageFont.truetype(str(HERE / 'Inter.ttf'), round(px * u))
            f.set_variation_by_axes([min(32, max(14, px)), 600 if bold else 450])  # optical size, weight
        except (OSError, ValueError):
            f = ImageFont.truetype(f"C:/Windows/Fonts/{'seguisb' if bold else 'segoeui'}.ttf", round(px * u))
        _fonts[key] = f
    return _fonts[key]


def accounts(data):
    return {a['name']: a for a in (data or {}).get('accounts', [])}


def win(acc, label):
    return next((w for w in (acc or {}).get('windows', []) if w['label'] == label), None)


def finish(img, w, h):
    return img.resize((round(w * Z), round(h * Z)), Image.LANCZOS)


# ---------- taskbar strip ----------
STRIP_W, STRIP_H = 218, 40


def render_strip(data, state, sl):
    u = S * Z
    img = Image.new('RGB', (round(STRIP_W * u), round(STRIP_H * u)), TASKBAR_BG)
    d = ImageDraw.Draw(img)
    if state:  # hover / open highlight
        d.rounded_rectangle([0, 0, img.width - 1, img.height - 1], radius=6 * u,
                            fill=(46, 46, 46) if state == 'open' else (40, 40, 40))
    accs = accounts(data)
    f = font(9, True, u)
    top = (STRIP_H - 3 * 13) / 2
    for i, slot in enumerate(sl):
        col, row = i % 2, i // 2
        x = 6 + col * (97 + 12)
        cy = top + row * 13 + 6.5
        start, end, _ = slot['col']
        w = win(accs.get(slot['id']), 'week')
        d.text((x * u, cy * u), slot['label'][:4], font=f, fill=(225, 225, 230), anchor='lm')
        lit = round(w['used'] / 10) if w else 0
        unlit = tuple(round(c * 0.32) + 22 for c in start)
        for k in range(10):
            sx = x + 26 + 4 + k * 4
            colr = (lerp(start, end, k / (lit - 1)) if lit > 1 else start) if k < lit else unlit
            d.rectangle([sx * u, (cy - 2.5) * u, (sx + 3) * u - 1, (cy + 2.5) * u - 1], fill=colr)
        d.text(((x + 26 + 4 + 39 + 4 + 24) * u, cy * u), f"{w['used']}%" if w else '–', font=f,
               fill=(225, 225, 230), anchor='rm')
    out = finish(img, STRIP_W, STRIP_H)
    if not state:  # let the real taskbar show through the plain background
        px = out.load()
        for yy in range(out.height):
            for xx in range(out.width):
                if px[xx, yy] == TASKBAR_BG:
                    px[xx, yy] = KEY
    return out


# ---------- ring card ----------
CARD_W, CARD_H, DISC = 520, 264, 240
RING_W, STEP = 15, 17


def draw_label(img, u, cx, cy, r, text, colour, start=5):
    f = font(10, True, u)
    arc = start * u
    for ch in text:
        gw = f.getlength(ch)
        a = (arc + gw / 2) / r  # radians clockwise from 12 o'clock
        size = round(f.size * 2.4)  # room for descenders after the baseline shift
        g = Image.new('RGBA', (size, size), (0, 0, 0, 0))
        ImageDraw.Draw(g).text((size / 2, size / 2 + 3.5 * u), ch, font=f, fill=colour, anchor='ms')  # baseline under the ring centre-line
        g = g.rotate(-math.degrees(a), resample=Image.BICUBIC, expand=True)
        px, py = cx + r * math.sin(a), cy - r * math.cos(a)
        img.paste(g, (round(px - g.width / 2), round(py - g.height / 2)), g)
        arc += gw


def draw_stars(d, u, ox, oy):
    rng = random.Random(7)
    dcx, dcy = ox + DISC / 2, oy + DISC / 2
    hole_r = 109.5 - STEP * 5 - RING_W / 2 - 2.5

    def bg_point():
        while True:
            sx = rng.uniform(6, 258)
            sy = rng.uniform(6, CARD_H - 6)
            if sx < 16 and sy < 16 and math.hypot(sx - 16, sy - 16) > 10:
                continue
            if sx < 16 and sy > CARD_H - 16 and math.hypot(sx - 16, sy - (CARD_H - 16)) > 10:
                continue
            if math.hypot(sx - dcx, sy - dcy) > DISC / 2 + 3:
                return sx, sy

    def hole_point():
        a = rng.uniform(0, 2 * math.pi)
        dist = math.sqrt(rng.random()) * hole_r
        return dcx + dist * math.cos(a), dcy + dist * math.sin(a)

    for sx, sy in [hole_point() for _ in range(8)] + [bg_point() for _ in range(52)]:
        sr = rng.uniform(0.4, 0.9) * u
        g = rng.randint(90, 140)
        d.ellipse([sx * u - sr, sy * u - sr, sx * u + sr, sy * u + sr], fill=(g, g, g))

    for bg, (sx, sy) in [((0, 0, 0), hole_point())] + [((30, 30, 33), bg_point()) for _ in range(6)]:
        sr = rng.uniform(1.0, 1.6) * u
        gr = sr * 2.4
        glow = lerp(bg, (235, 240, 255), 0.25)
        d.ellipse([sx * u - gr, sy * u - gr, sx * u + gr, sy * u + gr], fill=glow)
        d.ellipse([sx * u - sr, sy * u - sr, sx * u + sr, sy * u + sr], fill=(235, 240, 255))


def draw_disc(img, d, u, ox, oy, accs, sl):
    cx, cy = (ox + DISC / 2) * u, (oy + DISC / 2) * u
    d.ellipse([ox * u, oy * u, (ox + DISC) * u, (oy + DISC) * u], fill=(0, 0, 0))
    draw_stars(d, u, ox, oy)
    w = RING_W * u
    labels = []
    for i, slot in enumerate(sl):
        start, end, track = slot['col']
        name = slot['label'][:4]  # the ring has room for about four letters
        r = (109.5 - STEP * i) * u
        box = [cx - r - w / 2, cy - r - w / 2, cx + r + w / 2, cy + r + w / 2]  # Pillow arcs grow inward from the box edge
        d.arc(box, 0, 360, fill=track, width=round(w))
        wk = win(accs.get(slot['id']), 'week')
        total = min(wk['used'], 100) * 3.6 if wk else 0
        if total > 0:
            steps = max(1, math.ceil(total * 2))
            for k in range(steps + 1):
                deg = min(k * 0.5, total)
                a = math.radians(-90 + deg)
                ex, ey = cx + r * math.cos(a), cy + r * math.sin(a)
                d.ellipse([ex - w / 2, ey - w / 2, ex + w / 2, ey + w / 2],
                          fill=lerp(start, end, deg / total))
        text_w = font(10, True, u).getlength(name) / u
        arc_len = math.radians(total) * r / u
        fits = arc_len >= 5 + text_w + 8 + 7.5
        # short pill: dark text on it can't fit, so start the name just past the pill's round end
        start = 5 if fits or total == 0 else arc_len + RING_W / 2 + 4
        labels.append((r, name, (10, 10, 14) if fits else end, start))
    for r, name, ink, start in labels:
        draw_label(img, u, cx, cy, r, name, ink, start)


def reset_text(ts):
    if not ts:
        return ''
    t = datetime.fromtimestamp(ts)
    day = 'today' if t.date() == datetime.now().date() else t.strftime('%a %d %b').replace(' 0', ' ')
    return f"resets {day} {t.strftime('%I:%M %p').lstrip('0').lower()}"


def render_card(data, sl, status=''):
    u = S * Z
    img = Image.new('RGB', (round(CARD_W * u), round(CARD_H * u)), KEY)
    d = ImageDraw.Draw(img)
    d.rounded_rectangle([0, 0, img.width - 1, img.height - 1], radius=16 * u, fill=(58, 58, 62))
    d.rounded_rectangle([1 * u, 1 * u, img.width - 1 - u, img.height - 1 - u], radius=15 * u, fill=(30, 30, 33))
    accs = accounts(data)
    draw_disc(img, d, u, 12, 12, accs, sl)
    x0, y0, lw = 264, 14, 244
    for i, slot in enumerate(sl):
        start, end, _ = slot['col']
        name = slot['label']
        acc = accs.get(slot['id'])
        wk, h5 = win(acc, 'week'), win(acc, '5h')
        top = y0 + i * 33
        mid = top + 16.5
        d.rounded_rectangle([x0 * u, (mid - 11) * u, (x0 + 4) * u, (mid + 11) * u], radius=2 * u, fill=start)
        d.text(((x0 + 13) * u, (mid - 1) * u), name, font=font(12, True, u), fill=(255, 255, 255), anchor='ls')
        parts = ([f"5h {h5['used']}%"] if h5 else []) + ([reset_text(wk['resets'])] if wk else [])
        err = (acc or {}).get('error')
        if parts:
            if acc.get('stale'):  # short: the reset text gives way so the line never runs into the %
                parts = parts[:1] if h5 else []
                parts.append(f"old · {plain(err).split(',')[0]}")
            sub = ' · '.join(parts)
        elif err:
            sub = f"can't read: {plain(err)}"
        else:
            sub = 'no data'
        d.text(((x0 + 13) * u, (mid + 2) * u), sub, font=font(10, False, u), fill=(160, 160, 166), anchor='lt')
        d.text(((x0 + lw) * u, mid * u), f"{wk['used']}%" if wk else '–', font=font(16, True, u), fill=end, anchor='rm')
        if i < len(sl) - 1:
            d.line([x0 * u, (top + 33) * u, (x0 + lw) * u, (top + 33) * u], fill=(48, 48, 52), width=max(1, round(u)))
    if data:
        t = datetime.fromtimestamp(data['at'])
        stamp = t.strftime('%I:%M %p').lstrip('0').lower()
        if t.date() != datetime.now().date():
            stamp = t.strftime('%a %d %b ').replace(' 0', ' ') + stamp
    else:
        stamp = 'never'
    d.text((x0 * u, (CARD_H - 10) * u), f'Updated {stamp}' + (f' · {status}' if status else ''), font=font(9, False, u), fill=(130, 130, 136), anchor='ls')
    return finish(img, CARD_W, CARD_H)


# ---------- Windows helpers ----------
def taskbar_rect():
    bar = user32.FindWindowW('Shell_TrayWnd', None)
    r = wintypes.RECT()
    if bar and user32.GetWindowRect(bar, ctypes.byref(r)) and r.right > r.left:
        return r.left, r.top, r.right, r.bottom
    sw, sh = user32.GetSystemMetrics(0), user32.GetSystemMetrics(1)
    return 0, sh - round(48 * Z), sw, sh


EASE = [(20, 0.0), (12, 0.41), (6, 0.69), (3, 0.86), (1, 0.94), (0, 0.98), (0, 0.98)]


class App:
    def __init__(self):
        self.data, self.hover, self.open, self.anim = None, False, False, 0
        self.status, self.fetching = '', False
        self.settings, self.settings_win = load_settings(), None
        try:
            self.data = json.loads(LAST.read_text())
        except (OSError, ValueError):
            pass
        self.refresh_id, self._strip_rect = None, None
        self.root = root = tk.Tk()
        root.overrideredirect(True)
        root.attributes('-topmost', True)
        root.attributes('-transparentcolor', KEY_HEX)
        root.config(bg=KEY_HEX)
        self.strip = tk.Label(root, bg=KEY_HEX, bd=0, cursor='hand2')
        self.strip.pack()
        self.strip.bind('<Button-1>', lambda e: self.toggle())
        self.strip.bind('<Enter>', lambda e: self.set_hover(True))
        self.strip.bind('<Leave>', lambda e: self.set_hover(False))
        menu = tk.Menu(root, tearoff=0)
        menu.add_command(label='Refresh now', command=self.fetch_async)
        menu.add_command(label='Settings', command=self.open_settings)
        menu.add_command(label='Quit', command=root.destroy)
        self.strip.bind('<Button-3>', lambda e: menu.tk_popup(e.x_root, e.y_root))

        self.card = tk.Toplevel(root)
        self.card.overrideredirect(True)
        self.card.attributes('-topmost', True)
        self.card.attributes('-transparentcolor', KEY_HEX)
        self.card.attributes('-alpha', 0.0)
        self.card.config(bg=KEY_HEX)
        self.card_label = tk.Label(self.card, bg=KEY_HEX, bd=0)
        self.card_label.pack()
        self.card.bind('<Escape>', lambda e: self.open and self.toggle())
        self.card.withdraw()

        self.draw_strip()
        self.dock()
        self.fetch_async()
        root.after(100, self.watch_clicks)

    # drawing
    def slots(self):
        return slots(self.settings, self.data)

    def draw_strip(self):
        state = 'open' if self.open else 'hover' if self.hover else None
        self.strip_img = ImageTk.PhotoImage(render_strip(self.data, state, self.slots()))
        self.strip.config(image=self.strip_img)

    def set_hover(self, on):
        self.hover = on
        self.draw_strip()

    def dock(self):
        tb = taskbar_rect()
        w, h = round(STRIP_W * Z), round(STRIP_H * Z)
        x = tb[0] + round(8 * Z)  # left end of the taskbar (icons are centred, widgets button is off)
        y = tb[1] + (tb[3] - tb[1] - h) // 2
        rect = (w, h, x, y)
        if rect != self._strip_rect:
            self._strip_rect = rect
            self.root.geometry(f'{w}x{h}+{x}+{y}')
        flags = SWP_NOSIZE | SWP_NOACTIVATE | SWP_NOOWNERZORDER
        hwnd = user32.GetParent(self.root.winfo_id())
        bar = user32.FindWindowW('Shell_TrayWnd', None)
        if hwnd and bar and user32.GetWindow(hwnd, 4) != bar:  # GW_OWNER
            # owned by the taskbar: Windows keeps an owned window above its owner, so clicking the taskbar can't cover us
            user32.SetWindowLongPtrW(hwnd, -8, bar)  # GWLP_HWNDPARENT; re-done if Explorer restarts
        if hwnd:
            user32.SetWindowPos(hwnd, HWND_TOPMOST, x, y, 0, 0, flags)
        if self.open:
            card_hwnd = user32.GetParent(self.card.winfo_id())
            if card_hwnd:
                user32.SetWindowPos(card_hwnd, HWND_TOPMOST, 0, 0, 0, 0, flags | SWP_NOMOVE)
        self.root.after(250, self.dock)

    # roll-out
    def card_pos(self):
        tb = taskbar_rect()
        return tb[0] + round(12 * Z), tb[1] - round(8 * Z) - round(CARD_H * Z)

    def toggle(self):
        self.open = not self.open
        self.anim += 1
        self.draw_strip()
        if self.open:
            if not self.data or datetime.now().timestamp() - self.data['at'] > STALE_S:
                self.fetch_async()
            self.card_img = ImageTk.PhotoImage(render_card(self.data, self.slots(), self.status))
            self.card_label.config(image=self.card_img)
            self.card.attributes('-alpha', 0.0)
            self.card.deiconify()
            self.step(0, 1, 30, self.anim)
            self.card.focus_force()
        else:
            self.step(6, -1, 20, self.anim)

    def step(self, i, di, ms, token):
        if token != self.anim:
            return  # a newer toggle took over
        x, y = self.card_pos()
        off, alpha = EASE[i]
        self.card.geometry(f'+{x}+{y + round(off * Z)}')
        self.card.attributes('-alpha', alpha)
        nxt = i + di
        if 0 <= nxt <= 6:
            self.root.after(ms, self.step, nxt, di, ms, token)
        elif di < 0:
            self.card.withdraw()

    def watch_clicks(self):
        if self.open and user32.GetAsyncKeyState(0x01) & 0x8000:
            pt = wintypes.POINT()
            user32.GetCursorPos(ctypes.byref(pt))
            inside = lambda wdg: (wdg.winfo_rootx() <= pt.x < wdg.winfo_rootx() + wdg.winfo_width()
                                  and wdg.winfo_rooty() <= pt.y < wdg.winfo_rooty() + wdg.winfo_height())
            if not inside(self.card) and not inside(self.root):
                self.toggle()
        self.root.after(100, self.watch_clicks)

    # data
    def schedule(self, ms):
        if self.refresh_id is not None:
            self.root.after_cancel(self.refresh_id)
        self.refresh_id = self.root.after(ms, self.fetch_async)

    def fetch_async(self):
        if self.refresh_id is not None:
            self.root.after_cancel(self.refresh_id)
            self.refresh_id = None
        if self.fetching:
            return
        self.fetching = True
        self.set_status('checking…')
        threading.Thread(target=self.fetch, daemon=True).start()

    def set_status(self, text):
        self.status = text
        if self.open:
            self.card_img = ImageTk.PhotoImage(render_card(self.data, self.slots(), text))
            self.card_label.config(image=self.card_img)

    def log(self, text):
        try:
            with LOG.open('a') as f:
                f.write(f'{datetime.now():%Y-%m-%d %H:%M} {text}\n')
        except OSError:
            pass

    def failed(self, reason):
        self.fetching = False
        self.log(f'whole check failed: {reason}')
        self.set_status(f'check failed ({plain(reason)}), retrying in 2 min')
        self.schedule(RETRY_MS)

    def fetch(self):
        try:
            res = subprocess.run(FETCH, capture_output=True, text=True, timeout=420, check=True,
                                 creationflags=getattr(subprocess, 'CREATE_NO_WINDOW', 0))
            data = json.loads(res.stdout.strip().splitlines()[-1])
        except Exception as e:  # keep last good numbers; retry soon
            self.root.after(0, self.failed, type(e).__name__)
            return
        self.root.after(0, self.got, data)

    def got(self, data):
        old = accounts(self.data)
        for acc in data.get('accounts', []):
            prev = old.get(acc['name'])
            if acc.get('error') and prev and prev.get('windows'):
                acc['windows'] = prev['windows']
                acc['stale'] = True
        self.data, self.fetching = data, False
        try:
            LAST.write_text(json.dumps(data))
        except OSError:
            pass
        errs = [f"{a['name']} {a['error']}" for a in data.get('accounts', []) if a.get('error')]
        if errs:
            self.log('; '.join(errs))
        self.draw_strip()
        self.set_status('retrying in 2 min' if errs else '')
        self.schedule(RETRY_MS if errs else self.settings['every'] * 60 * 1000)

    def open_settings(self):
        if self.settings_win and self.settings_win.top.winfo_exists():
            self.settings_win.top.lift()
            return
        self.settings_win = SettingsWindow(self)

    def apply_settings(self, new):
        self.settings = new
        self.draw_strip()
        self.set_status(self.status)
        self.fetch_async()  # accounts may have changed


# ---------- settings window ----------
BG, FIELD, LINE, INK, MUTED, BLUE = '#1e1e21', '#141416', '#3a3a3e', '#e1e1e6', '#82828a', '#2d7dff'
GOOD, WARN = '#3cc88c', '#f0b43c'
STARTUP = Path(os.environ.get('APPDATA', '')) / 'Microsoft/Windows/Start Menu/Programs/Startup/tolong-usage.lnk'


def set_startup(on):
    if not on:
        STARTUP.unlink(missing_ok=True)
        return
    pyw = Path(sys.executable).with_name('pythonw.exe')
    script = (f"$s=(New-Object -ComObject WScript.Shell).CreateShortcut('{STARTUP}');"
              f"$s.TargetPath='{pyw}';$s.Arguments='\"{HERE / 'widget.pyw'}\"';$s.WorkingDirectory='{HERE}';$s.Save()")
    subprocess.run(['powershell', '-NoProfile', '-Command', script], check=True,
                   creationflags=getattr(subprocess, 'CREATE_NO_WINDOW', 0))


def wsl_folder(path):
    """A folder picked in Windows (\\\\wsl.localhost\\Ubuntu\\home\\me\\.x) as its WSL path (/home/me/.x)."""
    parts = path.replace('\\', '/').lstrip('/').split('/')
    if parts and parts[0].lower() in ('wsl.localhost', 'wsl$') and len(parts) > 2:
        return '/' + '/'.join(parts[2:])
    return path


def status_of(acc):
    if acc is None:
        return 'not checked yet', MUTED
    if acc.get('missing'):
        return 'not found', MUTED
    if acc.get('error'):
        return plain(acc['error']), WARN
    return 'found', GOOD


class Switch(tk.Canvas):
    def __init__(self, parent, on, command=None):
        w, h = round(34 * Z), round(18 * Z)
        super().__init__(parent, width=w, height=h, bg=BG, highlightthickness=0, cursor='hand2')
        self.on, self.command, self.w, self.h = on, command, w, h
        self.bind('<Button-1>', lambda e: self.set(not self.on))
        self.draw()

    def set(self, on):
        self.on = on
        self.draw()
        if self.command:
            self.command(on)

    def draw(self):
        self.delete('all')
        w, h, r = self.w, self.h, self.h / 2
        fill = BLUE if self.on else '#3a3a3e'
        self.create_oval(0, 0, h, h, fill=fill, outline=fill)
        self.create_oval(w - h, 0, w, h, fill=fill, outline=fill)
        self.create_rectangle(r, 0, w - r, h, fill=fill, outline=fill)
        x = w - r if self.on else r
        k = r - 3 * Z
        self.create_oval(x - k, r - k, x + k, r + k, fill='#ffffff', outline='#ffffff')


class SettingsWindow:
    def __init__(self, app):
        self.app = app
        cur = app.settings
        self.accounts = [dict(a) for a in cur['accounts']]
        self.colours = tk.StringVar(value=cur.get('colours', 'classic'))
        self.every = tk.IntVar(value=cur.get('every', 30))
        self.startup = STARTUP.exists()
        self.top = top = tk.Toplevel(app.root)
        top.title('Usage widget settings')
        top.configure(bg=BG)
        top.resizable(False, False)
        top.attributes('-topmost', True)
        self.f = ('Segoe UI', 10)
        self.fb = ('Segoe UI Semibold', 10)
        self.small = ('Segoe UI', 8)
        self.mono = ('Consolas', 8)
        body = tk.Frame(top, bg=BG, padx=16, pady=10)
        body.pack(fill='both')
        self.heading(body, 'ACCOUNTS')
        self.rows = tk.Frame(body, bg=BG)
        self.rows.pack(fill='x')
        self.build_rows()

        self.heading(body, 'ADD ACCOUNT')
        add = tk.Frame(body, bg=BG)
        add.pack(fill='x')
        self.new_tool = tk.StringVar(value='Claude')
        om = tk.OptionMenu(add, self.new_tool, *TOOLS.values())
        om.config(bg=FIELD, fg=INK, activebackground=LINE, activeforeground=INK, highlightthickness=0, bd=0,
                  relief='flat', font=self.f, width=10)
        om['menu'].config(bg=FIELD, fg=INK, font=self.f)
        om.pack(side='left')
        self.new_folder = self.entry(add, '', width=22)
        self.new_folder.pack(side='left', padx=6, fill='x', expand=True, ipady=3)
        self.button(add, 'Browse', self.browse).pack(side='left')
        self.button(add, 'Add', self.add).pack(side='left', padx=(6, 0))

        self.heading(body, 'COLOURS')
        tiles = tk.Frame(body, bg=BG)
        tiles.pack(fill='x')
        self.tiles = {}
        for key in PALETTES:
            c = tk.Canvas(tiles, width=round(74 * Z), height=round(68 * Z), bg=FIELD, highlightthickness=0, cursor='hand2')
            c.pack(side='left', padx=(0, 5))
            c.bind('<Button-1>', lambda e, k=key: self.pick(k))
            self.tiles[key] = c
        self.draw_tiles()

        self.heading(body, 'GENERAL')
        g = tk.Frame(body, bg=BG)
        g.pack(fill='x', pady=(0, 4))
        tk.Label(g, text='Check usage every', bg=BG, fg=INK, font=self.f).grid(row=0, column=0, sticky='w')
        seg = tk.Frame(g, bg=LINE, padx=1, pady=1)
        seg.grid(row=0, column=1, sticky='e')
        for m in (15, 30, 60):
            tk.Radiobutton(seg, text=f'{m} min', value=m, variable=self.every, indicatoron=0, bd=0, width=7,
                           bg=FIELD, fg=INK, selectcolor=BLUE, activebackground=LINE, activeforeground=INK,
                           font=self.f, cursor='hand2').pack(side='left', ipady=2)
        tk.Label(g, text='Start with Windows', bg=BG, fg=INK, font=self.f).grid(row=1, column=0, sticky='w', pady=(10, 0))
        Switch(g, self.startup, lambda on: setattr(self, 'startup', on)).grid(row=1, column=1, sticky='e', pady=(10, 0))
        g.columnconfigure(0, weight=1)

        foot = tk.Frame(top, bg=BG, padx=16, pady=12)
        foot.pack(fill='x')
        tk.Frame(top, bg=LINE, height=1).place(in_=foot, relx=0, rely=0, relwidth=1)
        self.button(foot, 'Save', self.save, primary=True).pack(side='right')
        self.button(foot, 'Cancel', top.destroy).pack(side='right', padx=6)
        top.bind('<Escape>', lambda e: top.destroy())
        top.update_idletasks()
        try:  # dark title bar to match (Windows 10 20H1+ / 11)
            ctypes.windll.dwmapi.DwmSetWindowAttribute(user32.GetParent(top.winfo_id()), 20,
                                                       ctypes.byref(ctypes.c_int(1)), 4)
        except (AttributeError, OSError):
            pass
        top.geometry(f'+{(top.winfo_screenwidth() - top.winfo_width()) // 2}+{(top.winfo_screenheight() - top.winfo_height()) // 3}')
        top.focus_force()

    # small builders
    def heading(self, parent, text):
        tk.Label(parent, text=text, bg=BG, fg=MUTED, font=('Segoe UI Semibold', 8)).pack(anchor='w', pady=(12, 4))

    def entry(self, parent, text, width=18):
        e = tk.Entry(parent, bg=FIELD, fg=INK, insertbackground=INK, relief='flat', font=self.fb, width=width,
                     highlightthickness=1, highlightbackground=LINE, highlightcolor=BLUE)
        e.insert(0, text)
        return e

    def button(self, parent, text, command, primary=False):
        return tk.Button(parent, text=text, command=command, bg=BLUE if primary else '#2a2a2e', fg='#ffffff',
                         activebackground='#4a90ff' if primary else LINE, activeforeground='#ffffff', relief='flat',
                         bd=0, padx=12, pady=3, font=self.fb, cursor='hand2')

    # accounts
    def colour_of(self, idx):
        a = self.accounts[idx]
        k = sum(1 for b in self.accounts[:idx] if b['tool'] == a['tool'] and b.get('show', True))
        return '#%02x%02x%02x' % ring_colours(self.colours.get(), a['tool'], k)[0]

    def build_rows(self):
        for w in self.rows.winfo_children():
            w.destroy()
        self.bars, self.names = [], []
        data = accounts(self.app.data)
        for i, a in enumerate(self.accounts):
            row = tk.Frame(self.rows, bg=BG, pady=5)
            row.pack(fill='x')
            bar = tk.Frame(row, bg=self.colour_of(i), width=round(4 * Z))
            bar.pack(side='left', fill='y', padx=(0, 10))
            self.bars.append(bar)
            Switch(row, a.get('show', True), lambda on, i=i: self.toggle(i, on)).pack(side='left', padx=(0, 10))
            mid = tk.Frame(row, bg=BG)
            mid.pack(side='left', fill='x', expand=True)
            name = self.entry(mid, a.get('name') or a['id'])
            name.grid(row=0, column=0, sticky='w', ipady=2)
            self.names.append(name)
            renamed = a.get('name') and a['name'] != a['id']
            tk.Label(mid, text=f"was {a['id']}" if renamed else TOOLS.get(a['tool'], a['tool']), bg=BG, fg=MUTED,
                     font=self.small).grid(row=0, column=1, sticky='nw', padx=8)
            tk.Label(mid, text=a['folder'], bg=BG, fg=MUTED, font=self.mono).grid(row=1, column=0, columnspan=2, sticky='w')
            text, colour = status_of(data.get(a['id'])) if a.get('show', True) else ('hidden', MUTED)
            tk.Label(row, text=f'● {text}', bg=BG, fg=colour, font=('Segoe UI Semibold', 8)).pack(side='right')
            tk.Frame(self.rows, bg='#2c2c30', height=1).pack(fill='x')

    def keep_names(self):
        for a, e in zip(self.accounts, self.names):
            text = e.get().strip()
            a['name'] = '' if text in ('', a['id']) else text

    def toggle(self, i, on):
        self.accounts[i]['show'] = on
        self.recolour()

    def recolour(self):
        for i, bar in enumerate(self.bars):
            bar.config(bg=self.colour_of(i))

    def browse(self):
        path = filedialog.askdirectory(parent=self.top, title='Folder with the login (inside WSL)',
                                       initialdir='\\\\wsl.localhost')
        if path:
            self.new_folder.delete(0, 'end')
            self.new_folder.insert(0, wsl_folder(path))

    def add(self):
        folder = self.new_folder.get().strip()
        if not folder:
            messagebox.showinfo('Add account', 'Type or browse to the folder that holds the login.', parent=self.top)
            return
        tool = next(k for k, v in TOOLS.items() if v == self.new_tool.get())
        prefix = {'claude': 'cc', 'codex': 'gpt', 'agy': 'agy'}[tool]
        ids = {a['id'] for a in self.accounts}
        n = 2
        while f'{prefix}{n}' in ids:
            n += 1
        self.keep_names()
        self.accounts.append({'id': f'{prefix}{n}', 'tool': tool, 'folder': folder, 'name': '', 'show': True})
        self.new_folder.delete(0, 'end')
        self.build_rows()

    # colours
    def pick(self, key):
        self.colours.set(key)
        self.draw_tiles()
        self.recolour()

    def draw_tiles(self):
        for key, c in self.tiles.items():
            c.delete('all')
            w, h = int(c['width']), int(c['height'])
            picked = key == self.colours.get()
            c.create_rectangle(1, 1, w - 2, h - 2, outline='#ffffff' if picked else LINE, width=2 if picked else 1)
            cx, cy = w / 2, 26 * Z
            for i, hx in enumerate(PALETTES[key][1].split()):
                r = (19 - i * 3) * Z
                rgb = hex_rgb(hx)
                c.create_oval(cx - r, cy - r, cx + r, cy + r, outline='#%02x%02x%02x' % tuple(round(v * .24) for v in rgb), width=2 * Z)
                c.create_arc(cx - r, cy - r, cx + r, cy + r, start=90, extent=-(300 - i * 40), style='arc', outline=hx, width=2 * Z)
            c.create_text(cx, h - 10 * Z, text=PALETTES[key][0], fill='#ffffff' if picked else '#a0a0a6',
                          font=('Segoe UI Semibold' if picked else 'Segoe UI', 8))

    # save
    def save(self):
        self.keep_names()
        if sum(1 for a in self.accounts if a.get('show', True)) > MAX_SHOWN:
            messagebox.showinfo('Settings', f'The widget has room for {MAX_SHOWN} accounts. Switch some off first.',
                                parent=self.top)
            return
        new = {'accounts': self.accounts, 'colours': self.colours.get(), 'every': self.every.get()}
        try:
            SETTINGS.write_text(json.dumps(new, indent=2))
            if self.startup != STARTUP.exists():
                set_startup(self.startup)
        except (OSError, subprocess.CalledProcessError) as e:
            messagebox.showerror('Settings', f"Couldn't save the settings: {e}", parent=self.top)
            return
        self.top.destroy()
        self.app.apply_settings(new)


def single_instance():
    ctypes.windll.kernel32.CreateMutexW(None, False, 'Local\\ai-usage-strip')
    return ctypes.windll.kernel32.GetLastError() != 183  # ERROR_ALREADY_EXISTS


if __name__ == '__main__':
    if len(sys.argv) == 3 and sys.argv[1] == '--preview':  # render PNGs from a JSON file, no window
        sample = json.loads(Path(sys.argv[2]).read_text())
        sl = slots(load_settings(), sample)
        render_strip(sample, None, sl).save(HERE / 'preview-strip.png')
        render_strip(sample, 'open', sl).save(HERE / 'preview-strip-open.png')
        render_card(sample, sl).save(HERE / 'preview-card.png')
    elif single_instance():
        App().root.mainloop()
