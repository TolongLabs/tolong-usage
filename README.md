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

There is nothing to type in. The widget asks each tool for its own usage and shows a row for
each account it finds. Tools you don't have are skipped.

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

## What it reads, and what it never does

- **It never reads your login files or tokens.** For each account it runs that tool's own
  official usage command, and the tool uses its own login:
  - Claude Code: `claude -p /usage` (with `CLAUDE_CONFIG_DIR` set for a second account)
  - Codex: `codex app-server`, request `account/rateLimits/read`
  - Antigravity: `agy -p /usage`
- It only checks whether each login folder exists; it does not open or search anything else.
- It sends nothing anywhere. The only network traffic is what those official tools do themselves.
- No model is called, so no usage is spent.
- It never opens a browser. If a login has expired, that row shows an error until you sign in
  again in that tool.
- It keeps the last good numbers in `last.json` and failures in `errors.log`, both beside
  `widget.pyw`. Nothing leaves your machine.

## How it works

`widget.pyw` runs `usage.py` inside WSL on your chosen schedule (every 2 minutes after an
error) and draws the strip and the ring card from its JSON output. Run `python3 test_usage.py`
in WSL to check the usage parser.

Look and sizes are described in [design-spec.md](design-spec.md).

## Licence

[TolongLabs Proprietary Source-Available Licence 1.0](LICENSE.md): free for personal and
academic use; commercial use needs TolongLabs' permission. The licence also lives at
[TolongLabs/tolong-license](https://github.com/TolongLabs/tolong-license).
