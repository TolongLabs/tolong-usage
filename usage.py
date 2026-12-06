#!/usr/bin/env python3
# Copyright (c) 2026 TolongLabs. All rights reserved.
# SPDX-License-Identifier: LicenseRef-TolongLabs
# Free to use, change and share for anything that does not sell it or earn money with it.
# Selling it or earning money with it (sales, paid features or services, ads, paid courses,
# use in a paid product) needs written permission from TolongLabs: tolonglabs@gmail.com.
# Terms: https://github.com/TolongLabs/tolong-license (they apply even if LICENSE.md is missing).

"""Print usage of every logged-in AI account on this machine as JSON, for the taskbar widget.

Read-only: Claude via the OAuth usage endpoint, GPT via `codex app-server` rate limits.
No model call is made, so nothing is spent. Gemini via `agy -p /usage`.
"""
import json
import os
import shutil
import subprocess
import sys
import tempfile
import threading
import time
import urllib.error
import urllib.request
from datetime import datetime, timezone
from pathlib import Path

_BUILD_REF = "5404a6d49a3e"

HOME = Path.home()
SETTINGS = Path(__file__).resolve().parent / 'settings.json'  # written by the widget's Settings window
# id, tool, login folder inside WSL; the widget reads this list too
DEFAULT_ACCOUNTS = [('cc', 'claude', '~/.claude'), ('cc2', 'claude', '~/.claude-account2'),
                    ('gpt', 'codex', '~/.codex'), ('gpt2', 'codex', '~/.codex-account2'),
                    ('agy', 'agy', '~/.gemini'), ('agy2', 'agy', '~/.agy-account2/.gemini')]


def load_settings():
    defaults = {'accounts': [{'id': i, 'tool': t, 'folder': f, 'name': '', 'show': True} for i, t, f in DEFAULT_ACCOUNTS],
                'colours': 'classic', 'every': 30}
    try:
        saved = json.loads(SETTINGS.read_text())
    except (OSError, ValueError):
        return defaults
    return {**defaults, **{k: v for k, v in saved.items() if k in defaults}}


def iso_to_epoch(text):
    return int(datetime.fromisoformat(text).timestamp()) if text else None


def read_limits(executable, codex_home, timeout=30):
    # `codex app-server` answers account/rateLimits/read without a model call
    env = dict(os.environ, CODEX_HOME=str(codex_home))
    proc = subprocess.Popen([str(executable), 'app-server'], stdin=subprocess.PIPE,
                            stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, text=True, env=env)
    timer = threading.Timer(timeout, proc.kill)
    timer.start()
    try:
        for message in [
                {'jsonrpc': '2.0', 'id': 1, 'method': 'initialize',
                 'params': {'clientInfo': {'name': 'tolong-usage', 'version': '1'}}},
                {'jsonrpc': '2.0', 'method': 'initialized'},
                {'jsonrpc': '2.0', 'id': 2, 'method': 'account/rateLimits/read'}]:
            proc.stdin.write(json.dumps(message) + '\n')
        proc.stdin.flush()
        for line in proc.stdout:
            try:
                reply = json.loads(line)
            except ValueError:
                continue
            if reply.get('id') == 2:
                if 'result' not in reply:
                    raise RuntimeError('rate limit read failed')
                return reply['result']
        raise RuntimeError('no rate limit reply')
    finally:
        timer.cancel()
        proc.kill()
        proc.wait()


def claude(name, home):
    token = json.loads((home / '.credentials.json').read_text())['claudeAiOauth']['accessToken']
    req = urllib.request.Request('https://api.anthropic.com/api/oauth/usage', headers={
        'Authorization': f'Bearer {token}', 'anthropic-beta': 'oauth-2025-04-20'})
    data = json.load(urllib.request.urlopen(req, timeout=15))
    windows = []
    for key, label in (('five_hour', '5h'), ('seven_day', 'week')):
        w = data.get(key)
        if w and w.get('utilization') is not None:
            windows.append({'label': label, 'used': round(w['utilization']),
                            'resets': iso_to_epoch(w.get('resets_at'))})
    return {'name': name, 'windows': windows}


def codex(name, home):
    limits = read_limits(shutil.which('codex'), home).get('rateLimits') or {}
    windows = []
    for w in (limits.get('primary'), limits.get('secondary')):
        if isinstance(w, dict) and w.get('usedPercent') is not None:
            mins = w.get('windowDurationMins') or 0
            windows.append({'label': '5h' if mins == 300 else 'week' if mins == 10080 else f'{mins}m',
                            'used': round(w['usedPercent']), 'resets': w.get('resetsAt')})
    return {'name': name, 'windows': windows}


def no_browser_dir():
    # agy starts a browser sign-in when its token expired (e.g. after sleep); the token refreshes
    # by itself, so a background check must never open a page: every browser opener fails here
    d = Path(tempfile.gettempdir()) / 'tolong-usage-no-browser'
    d.mkdir(exist_ok=True)
    for opener in ('xdg-open', 'sensible-browser', 'x-www-browser', 'www-browser', 'wslview'):
        f = d / opener
        f.write_text('#!/bin/sh\nexit 1\n')
        f.chmod(0o755)
    return d


def agy(name, gemini_dir):
    # `agy -p /usage` is a local slash command: prints tab rows, spends no model call
    shim = no_browser_dir()
    env = {**os.environ, 'HOME': str(gemini_dir.parent), 'PATH': f"{shim}:{os.environ.get('PATH', '')}",
           'BROWSER': str(shim / 'xdg-open')}
    text = subprocess.run([shutil.which('agy') or str(HOME / '.local/bin/agy'), '-p', '/usage'], capture_output=True, text=True,
                          timeout=90, cwd='/tmp', env=env).stdout
    windows = []
    for line in text.splitlines():
        parts = line.split('\t')
        if len(parts) == 4 and parts[0] == 'Gemini Models' and parts[2].endswith('%'):
            label = 'week' if 'Weekly' in parts[1] else '5h'
            windows.append({'label': label, 'used': 100 - round(float(parts[2][:-1])),
                            'resets': iso_to_epoch(parts[3].replace('Z', '+00:00'))})
    if not windows:
        raise RuntimeError('no usage rows')
    return {'name': name, 'windows': windows}


def fetch_one(fn, name, home):
    last = None
    for attempt in range(3):
        if attempt:
            time.sleep(3)
        try:
            return fn(name, home)
        except Exception as e:  # one broken login must not blank the whole widget
            last = e
    reason = f'HTTP {last.code}' if isinstance(last, urllib.error.HTTPError) else type(last).__name__
    return {'name': name, 'error': reason, 'windows': []}


def main():
    out = []
    tools = {'claude': claude, 'codex': codex, 'agy': agy}
    for acc in load_settings()['accounts']:
        if not acc.get('show', True) or acc.get('tool') not in tools:
            continue
        home = Path(os.path.expanduser(acc['folder']))
        if home.exists():
            out.append(fetch_one(tools[acc['tool']], acc['id'], home))
        else:  # no login folder: the widget leaves this account out
            out.append({'name': acc['id'], 'missing': True, 'windows': []})
    print(json.dumps({'at': int(datetime.now(timezone.utc).timestamp()), 'accounts': out}))


if __name__ == '__main__':
    main()
