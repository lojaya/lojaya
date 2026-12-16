import json
import os
import re
from datetime import date, datetime, timedelta, timezone

STATE_FILE = 'game/state.json'
WIB = timezone(timedelta(hours=7))
OPEN_HOUR = 9
REPO = 'https://github.com/lojaya/lojaya'
TITLE = re.compile(r'\s*ihsg\s*[|:]\s*(up|down)\s*', re.I)


def load():
    """Game state: pending guesses per session date, per-player [correct, played], and the last resolved session."""
    if not os.path.exists(STATE_FILE):
        return {'pending': {}, 'scores': {}, 'last': None}
    with open(STATE_FILE, encoding='utf-8') as f:
        return json.load(f)


def save(state):
    """Write the state back, sorted so diffs stay small."""
    os.makedirs(os.path.dirname(STATE_FILE), exist_ok=True)
    with open(STATE_FILE, 'w', encoding='utf-8') as f:
        json.dump(state, f, indent=1, sort_keys=True)
        f.write('\n')


def target_session(when):
    """The first weekday session that opens after `when` (WIB); guesses lock at the 09:00 open. Holidays roll forward when scoring."""
    day = when.date() + timedelta(days=1 if when.hour >= OPEN_HOUR else 0)
    while day.weekday() >= 5:
        day += timedelta(days=1)
    return day


def record(state, title, player, when):
    """Store one guess from an issue title like `ihsg|up`; returns the issue reply."""
    found = TITLE.fullmatch(title)
    if not found:
        return ('That title isn\'t a guess I can read. Open a new issue titled exactly `ihsg|up` or `ihsg|down`, '
                f'or use the links on the [profile]({REPO}).')
    guess = found.group(1).lower()
    session = target_session(when.astimezone(WIB))
    state['pending'].setdefault(session.isoformat(), {})[player] = guess
    return (f'Got it @{player}: **{guess.upper()}** for the IHSG session on {session:%a, %d %b %Y}. '
            f'It gets scored after that close, and the leaderboard lives on the [profile]({REPO}). '
            f'Changed your mind? Open another issue before 09:00 WIB that day; the latest guess counts.')


def score(state, points, today):
    """Resolve every pending session whose close is in `points` before `today`; a flat close counts as up."""
    closes = [(d, c) for d, c in points if d < today]
    for session in sorted(state['pending']):
        index = next((i for i, (d, _) in enumerate(closes) if d >= date.fromisoformat(session)), None)
        if not index:
            continue
        (day, close), (_, before) = closes[index], closes[index - 1]
        actual = 'up' if close >= before else 'down'
        guesses = state['pending'].pop(session)
        for player, guess in guesses.items():
            tally = state['scores'].setdefault(player, [0, 0])
            tally[0] += guess == actual
            tally[1] += 1
        state['last'] = {'session': day.isoformat(), 'actual': actual, 'change': round((close / before - 1) * 100, 2),
                         'right': sum(guess == actual for guess in guesses.values()), 'players': len(guesses)}


def render(state):
    """README block: how to play, the open round, the last result and the top five."""
    link = lambda guess: f'{REPO}/issues/new?title=ihsg%7C{guess}&body=Just+hit+%22Create%22.+An+Action+records+your+guess+and+closes+this+issue.'
    count = sum(len(guesses) for guesses in state['pending'].values())
    lines = [f'Will IHSG close higher next session? Pick one, hit create, an Action records it: '
             f'**[📈 Up]({link("up")})** · **[📉 Down]({link("down")})** '
             f'<sub>({count} open guess{"es" if count != 1 else ""} · each session locks at its 09:00 WIB open)</sub>']
    if state['last']:
        last = state['last']
        lines.append(f'\nLast round {date.fromisoformat(last["session"]):%d %b}: IHSG {"▲" if last["actual"] == "up" else "▼"} '
                     f'{abs(last["change"]):.2f}%, {last["right"]} of {last["players"]} called it.')
    board = sorted(state['scores'].items(), key=lambda item: (-item[1][0], -item[1][0] / item[1][1], item[0]))[:5]
    if board:
        lines.append('\n| # | Player | Correct | Played |\n|---|---|---|---|')
        lines += [f'| {rank} | [{player}](https://github.com/{player}) | {correct} | {played} |'
                  for rank, (player, (correct, played)) in enumerate(board, 1)]
    else:
        lines.append('\n<sub>No players yet. Be the first on the leaderboard.</sub>')
    return '\n'.join(lines)


def demo():
    """Self-check: lock time, weekend roll, holiday roll, flat counts as up, bad titles rejected."""
    friday_morning = datetime(2026, 12, 18, 8, 59, tzinfo=WIB)
    assert target_session(friday_morning) == date(2026, 12, 18)
    assert target_session(friday_morning.replace(hour=9)) == date(2026, 12, 21)
    state = {'pending': {}, 'scores': {}, 'last': None}
    assert 'Got it' in record(state, 'IHSG|Up', 'a', friday_morning)
    assert 'Got it' in record(state, ' ihsg : down ', 'b', friday_morning)
    assert "isn't" in record(state, 'ihsg up please', 'c', friday_morning)
    state['pending']['2026-12-25'] = {'c': 'up'}
    points = [(date(2026, 12, 17), 100.0), (date(2026, 12, 18), 100.0), (date(2026, 12, 28), 99.0)]
    score(state, points, date(2026, 12, 19))
    assert state['scores'] == {'a': [1, 1], 'b': [0, 1]} and '2026-12-25' in state['pending']
    score(state, points, date(2026, 12, 29))
    assert state['scores']['c'] == [0, 1] and not state['pending']
    print('game ok')


if __name__ == '__main__':
    import sys
    if sys.argv[1:] == ['record']:
        state = load()
        when = datetime.fromisoformat(os.environ['CREATED_AT'].replace('Z', '+00:00'))
        print(record(state, os.environ['TITLE'], os.environ['PLAYER'], when))
        save(state)
    else:
        demo()
