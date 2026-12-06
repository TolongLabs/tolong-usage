# tolong-usage

A small Windows taskbar widget that shows how much of your AI plan limits you have used:
Claude, GPT (Codex) and Gemini (Antigravity), up to two accounts each.

![Taskbar strip](docs/preview-strip.png)

Click the strip to open the ring card; click again, click away or press Esc to close it.
Right-click the strip for **Refresh now** and **Quit**.

![Ring card](docs/preview-card.png)

## What you need

- Windows 10 or 11 with WSL (Ubuntu or similar).
- Python 3 on Windows with Pillow: `py -m pip install pillow`.
- Inside WSL, the command-line tools you want to watch, already signed in:
  - Claude Code (`claude`), reads `~/.claude`
  - Codex (`codex`), reads `~/.codex`
  - Antigravity (`agy`), reads `~/.gemini`

## Setup

There is nothing to type in. The widget reads the sign-ins those tools already keep on your
machine and shows a row for each one it finds. Tools you don't have are skipped.

1. Download or clone this repo into a Windows folder, for example `C:\Users\<you>\tolong-usage`.
2. Double-click `widget.pyw` (or run `pyw widget.pyw`).
3. To start it with Windows, put a shortcut to `widget.pyw` in the Startup folder
   (press Win+R, type `shell:startup`).

Optional: put `Inter.ttf` ([Inter font](https://rsms.me/inter/)) beside `widget.pyw` for the
intended look; otherwise it uses Segoe UI.

### Second accounts

A second account is shown when its folder exists in WSL:

| Row  | Folder                         |
|------|--------------------------------|
| cc2  | `~/.claude-account2`           |
| gpt2 | `~/.codex-account2`            |
| agy2 | `~/.agy-account2/.gemini`      |

## How it works

`widget.pyw` runs `usage.py` inside WSL every 30 minutes (every 2 minutes after an error).
`usage.py` only reads usage: Claude through its OAuth usage endpoint, Codex through
`codex app-server`, Antigravity through `agy -p /usage`. No model is called, so nothing is
spent. It never opens a browser: if an Antigravity sign-in has expired, that row shows an
error until the tool refreshes its login.

The widget keeps the last good numbers in `last.json` and writes failures to `errors.log`,
both beside `widget.pyw`. Neither file leaves your machine.

Look and sizes are described in [design-spec.md](design-spec.md).

## Licence

[TolongLabs Proprietary Source-Available Licence 1.0](LICENSE.md): free for personal and
academic use; commercial use needs TolongLabs' permission. The licence also lives at
[TolongLabs/tolong-license](https://github.com/TolongLabs/tolong-license).
