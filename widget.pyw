"""AI usage strip: six weekly-usage bars docked at the left end of the Windows taskbar.

Click the strip to roll out the ring card (weekly rings + details); click again, click away or Esc to roll it back.
Right-click the strip for Refresh now / Quit. Data comes from usage.py (beside this file), run inside WSL every 30 minutes
(read-only, spends nothing). Look and sizes follow design-spec.md; font is Inter if Inter.ttf sits beside this file, else Segoe UI.
"""
import ctypes
import json
import math
import random
import subprocess
import sys
import threading
import tkinter as tk
from ctypes import wintypes
from datetime import datetime
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont, ImageTk

HERE = Path(__file__).resolve().parent
FETCH = ['wsl.exe', '-e', 'bash', '-lc', f"python3 \"$(wslpath -u '{HERE / 'usage.py'}')\""]  # login shell: codex lives on the profile PATH
REFRESH_MS = 30 * 60 * 1000
RETRY_MS = 2 * 60 * 1000
STALE_S = 5 * 60  # opening the card re-checks when numbers are older than this
LAST = HERE / 'last.json'  # last good numbers, so a restart never starts blank
LOG = HERE / 'errors.log'
PLAIN = {'HTTP 429': 'too many checks, will retry', 'HTTP 401': 'logged out', 'HTTP 403': 'logged out or blocked',
         'TimeoutExpired': 'timed out', 'RuntimeError': 'no usage rows', 'FileNotFoundError': 'app missing',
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

ORDER = ['cc', 'cc2', 'gpt', 'gpt2', 'agy', 'agy2']
# name: (fill start, fill end, track)
COL = {
    'cc': ((255, 45, 85), (255, 110, 150), (61, 11, 20)),
    'cc2': ((255, 140, 175), (255, 190, 210), (61, 34, 42)),
    'gpt': ((14, 140, 100), (60, 200, 140), (3, 34, 24)),
    'gpt2': ((105, 215, 150), (170, 240, 200), (25, 52, 36)),
    'agy': ((45, 125, 255), (90, 170, 255), (11, 30, 61)),
    'agy2': ((110, 185, 255), (170, 220, 255), (26, 44, 61)),
}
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


def render_strip(data, state):
    u = S * Z
    img = Image.new('RGB', (round(STRIP_W * u), round(STRIP_H * u)), TASKBAR_BG)
    d = ImageDraw.Draw(img)
    if state:  # hover / open highlight
        d.rounded_rectangle([0, 0, img.width - 1, img.height - 1], radius=6 * u,
                            fill=(46, 46, 46) if state == 'open' else (40, 40, 40))
    accs = accounts(data)
    f = font(9, True, u)
    top = (STRIP_H - 3 * 13) / 2
    for i, name in enumerate(ORDER):
        col, row = i % 2, i // 2
        x = 6 + col * (97 + 12)
        cy = top + row * 13 + 6.5
        start, end, _ = COL[name]
        w = win(accs.get(name), 'week')
        d.text((x * u, cy * u), name, font=f, fill=(225, 225, 230), anchor='lm')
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


def draw_disc(img, d, u, ox, oy, accs):
    cx, cy = (ox + DISC / 2) * u, (oy + DISC / 2) * u
    d.ellipse([ox * u, oy * u, (ox + DISC) * u, (oy + DISC) * u], fill=(0, 0, 0))
    draw_stars(d, u, ox, oy)
    w = RING_W * u
    labels = []
    for i, name in enumerate(ORDER):
        start, end, track = COL[name]
        r = (109.5 - STEP * i) * u
        box = [cx - r - w / 2, cy - r - w / 2, cx + r + w / 2, cy + r + w / 2]  # Pillow arcs grow inward from the box edge
        d.arc(box, 0, 360, fill=track, width=round(w))
        wk = win(accs.get(name), 'week')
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


def render_card(data, status=''):
    u = S * Z
    img = Image.new('RGB', (round(CARD_W * u), round(CARD_H * u)), KEY)
    d = ImageDraw.Draw(img)
    d.rounded_rectangle([0, 0, img.width - 1, img.height - 1], radius=16 * u, fill=(58, 58, 62))
    d.rounded_rectangle([1 * u, 1 * u, img.width - 1 - u, img.height - 1 - u], radius=15 * u, fill=(30, 30, 33))
    accs = accounts(data)
    draw_disc(img, d, u, 12, 12, accs)
    x0, y0, lw = 264, 14, 244
    for i, name in enumerate(ORDER):
        start, end, _ = COL[name]
        acc = accs.get(name)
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
        if i < 5:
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
    def draw_strip(self):
        state = 'open' if self.open else 'hover' if self.hover else None
        self.strip_img = ImageTk.PhotoImage(render_strip(self.data, state))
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
            self.card_img = ImageTk.PhotoImage(render_card(self.data, self.status))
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
            self.card_img = ImageTk.PhotoImage(render_card(self.data, text))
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
        self.schedule(RETRY_MS if errs else REFRESH_MS)


def single_instance():
    ctypes.windll.kernel32.CreateMutexW(None, False, 'Local\\ai-usage-strip')
    return ctypes.windll.kernel32.GetLastError() != 183  # ERROR_ALREADY_EXISTS


if __name__ == '__main__':
    if len(sys.argv) == 3 and sys.argv[1] == '--preview':  # render PNGs from a JSON file, no window
        sample = json.loads(Path(sys.argv[2]).read_text())
        render_strip(sample, None).save(HERE / 'preview-strip.png')
        render_strip(sample, 'open').save(HERE / 'preview-strip-open.png')
        render_card(sample).save(HERE / 'preview-card.png')
    elif single_instance():
        App().root.mainloop()
