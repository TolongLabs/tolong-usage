# tolong-usage

A small Windows taskbar widget that shows how much of your AI plan limits you have used:
Claude, GPT (Codex) and Gemini (Antigravity), up to two accounts each.

![Taskbar strip](docs/preview-strip.png)

Click the strip to open the ring card; click again, click away or press Esc to close it.
Right-click the strip for **Refresh now**, **Settings** and **Quit**.

![Ring card](docs/preview-card.png)

## What you need

- Windows 10 or 11 with WSL (Ubuntu or similar).
- Python 3 on Windows with Pillow: `py -m pip install pillow`.
- Inside WSL, the command-line tools you want to watch, already signed in:
  - Claude Code (`claude`), reads `~/.claude`
  - Codex (`codex`), reads `~/.codex`
  - Antigravity (`agy`), reads `~/.gemini`

## Setup

There is nothing to type in. The widget uses the sign-ins those tools already keep on your
computer and shows a row for each account it finds. Tools you don't have are skipped.

1. Download or clone this repo into a Windows folder, for example `C:\Users\<you>\tolong-usage`.
2. Double-click `widget.pyw` (or run `pyw widget.pyw`).
3. Right-click the strip, open **Settings** and switch on **Start with Windows** if you want it
   to start by itself.

Optional: put `Inter.ttf` ([Inter font](https://rsms.me/inter/)) beside `widget.pyw` for the
intended look; otherwise it uses Segoe UI.

### Settings

Right-click the strip and pick **Settings** to:

- switch accounts on or off and rename them (the ring shows the first four letters);
- add an account whose login lives in another WSL folder (up to six are shown);
- pick a colour set: Classic, Sunset, Ocean, Pastel or Colour safe;
- choose how often it checks (15, 30 or 60 minutes) and whether it starts with Windows.

Settings are saved in `settings.json` beside `widget.pyw`.

Out of the box it looks for these login folders in WSL:

| Row  | Tool        | Folder                    |
|------|-------------|---------------------------|
| cc   | Claude Code | `~/.claude`               |
| cc2  | Claude Code | `~/.claude-account2`      |
| gpt  | Codex       | `~/.codex`                |
| gpt2 | Codex       | `~/.codex-account2`       |
| agy  | Antigravity | `~/.gemini`               |
| agy2 | Antigravity | `~/.agy-account2/.gemini` |

## What it reads

Everything runs on your own computer, and nothing is sent to TolongLabs or anyone else.

- Claude: reads your own login from `~/.claude/.credentials.json` and asks Anthropic's usage
  address for your limits. The login goes only to Anthropic.
- Codex: asks `codex app-server` for its rate limits; Codex uses its own login.
- Antigravity: runs `agy -p /usage`; Antigravity uses its own login.

No model is called, so no usage is spent, and it never opens a browser.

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
