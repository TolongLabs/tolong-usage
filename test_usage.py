"""Run: python3 test_usage.py (no network, no logins needed)."""
from datetime import datetime
from zoneinfo import ZoneInfo

from usage import CLAUDE_ROW, parse_reset

KL = 'Asia/Kuala_Lumpur'
now = datetime.now(ZoneInfo(KL))
for text, hour, minute in (('Dec 8, 2pm', 14, 0), ('Dec 6, 3:19pm', 15, 19), ('Jan 2, 9am', 9, 0)):
    t = datetime.fromtimestamp(parse_reset(text, KL), ZoneInfo(KL))
    assert (t.hour, t.minute) == (hour, minute), (text, t)
    assert t > now.replace(year=now.year - 1), (text, t)
t = datetime.fromtimestamp(parse_reset('3pm', KL), ZoneInfo(KL))
assert t.hour == 15 and t > now, t
assert parse_reset('soon', KL) is None

m = CLAUDE_ROW.match('Current week (all models): 83% used · resets Dec 8, 2pm (Asia/Kuala_Lumpur)')
assert m and m[2] == '83' and m[3] == 'Dec 8, 2pm' and m[4] == KL
m = CLAUDE_ROW.match('Current session: 0% used')
assert m and m[2] == '0' and m[3] is None
assert not CLAUDE_ROW.match('Current week (Fable): 28% used · resets Dec 11, 2:59am (Asia/Kuala_Lumpur)')
print('ok')
