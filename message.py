import html
import json
import math
import os
import random
import re
import urllib.request
import xml.etree.ElementTree as ET
from datetime import date, datetime, timedelta, timezone
from email.utils import parsedate_to_datetime

MESSAGES_FILE = 'messages.json'
FEED_URL = 'https://iksandi.com/rss.xml'
CHART_URL = 'https://query1.finance.yahoo.com/v8/finance/chart/{}?range={}&interval=1d'
SGT = timezone(timedelta(hours=8), 'SGT')
THEMES = {
    'dark': dict(bg='#0d1117', border='#30363d', text='#c9d1d9', muted='#8b949e', grid='#21262d',
                 line='#338ced', up='#3fb950', down='#f85149', bar='#26a641'),
    'light': dict(bg='#ffffff', border='#d0d7de', text='#1f2328', muted='#656d76', grid='#eaeef2',
                  line='#257de0', up='#1a7f37', down='#cf222e', bar='#2da44e'),
}
TERMINAL = {
    'dark': dict(bg='#0d1117', bar='#161b22', border='#30363d', text='#c9d1d9', muted='#8b949e',
                 code='#ff9c47', block='#79c0ff', prompt='#3fb950'),
    'light': dict(bg='#ffffff', bar='#f6f8fa', border='#d0d7de', text='#1f2328', muted='#656d76',
                  code='#bc4c00', block='#0550ae', prompt='#1a7f37'),
}
WRAP = 84
GRAPHQL_URL = 'https://api.github.com/graphql'
CALENDAR_QUERY = 'query($login: String!) { user(login: $login) { contributionsCollection { contributionCalendar { totalContributions weeks { contributionDays { date contributionCount } } } } } }'
SITE = {}


def fetch(url):
    """Fetch a URL with a browser-like User-Agent and a short timeout."""
    req = urllib.request.Request(url, headers={'User-Agent': 'Mozilla/5.0'})
    with urllib.request.urlopen(req, timeout=15) as res:
        return res.read()


def message_of_the_day(today):
    """Walk a fixed shuffle of messages.json one per day, so nothing repeats until every message has shown."""
    with open(MESSAGES_FILE, encoding='utf-8') as f:
        messages = json.load(f)
    random.Random('lojaya').shuffle(messages)
    return messages[(today - date(2026, 1, 1)).days % len(messages)]


def latest_posts(count=3):
    """One Markdown line linking the newest English blog posts (Indonesian copies end in /id)."""
    items = [i for i in ET.fromstring(fetch(FEED_URL)).iter('item') if not i.findtext('link').endswith('/id')]
    posts = sorted(((parsedate_to_datetime(i.findtext('pubDate')), i.findtext('title'), i.findtext('link')) for i in items), reverse=True)[:count]
    SITE['posts'] = [{'title': title, 'link': link, 'date': f'{when:%b %d, %Y}'} for when, title, link in posts]
    return ' · '.join(f'[{title}]({link})' for _, title, link in posts)


def daily_closes(symbol, span):
    """Sorted (date, close) pairs from Yahoo, with the live price standing in for today's close."""
    result = json.loads(fetch(CHART_URL.format(symbol, span)))['chart']['result'][0]
    meta = result['meta']
    local = timezone(timedelta(seconds=meta['gmtoffset']))
    day = lambda t: datetime.fromtimestamp(t, local).date()
    by_day = {day(t): c for t, c in zip(result['timestamp'], result['indicators']['quote'][0]['close']) if c is not None}
    by_day[day(meta['regularMarketTime'])] = meta['regularMarketPrice']
    return sorted(by_day.items())


def market_svg(points, fx, theme):
    """One compact strip: IHSG close and changes, a 3-month sparkline, and exchange rates with their day change."""
    c = THEMES[theme]
    x0, x1, y0, y1 = 236, 500, 20, 74
    closes = [close for _, close in points]
    low, high = min(closes), max(closes)
    xy = [(x0 + i * (x1 - x0) / (len(closes) - 1), y1 - (close - low) / ((high - low) or 1) * (y1 - y0)) for i, close in enumerate(closes)]
    line = ' '.join(f'{x:.1f},{y:.1f}' for x, y in xy)
    day = (closes[-1] / closes[-2] - 1) * 100
    period = (closes[-1] / closes[0] - 1) * 100
    delta = lambda pct, color=True, dx=0: (f'<tspan dx="{dx}" fill="{(c["up"] if pct >= 0 else c["down"]) if color else c["muted"]}">'
                                     f'{"▲" if pct >= 0 else "▼"} {abs(pct):.2f}%</tspan>')
    rows = ''.join(f'<text x="552" y="{28 + n * 21}" fill="{c["muted"]}" font-size="12">{pair}</text>'
                   f'<text x="672" y="{28 + n * 21}" fill="{c["text"]}" font-size="14" font-weight="600" text-anchor="end">{now:,.{digits}f}</text>'
                   f'<text x="742" y="{28 + n * 21}" font-size="12" text-anchor="end">{delta(change, False)}</text>'
                   for n, (pair, now, change, digits) in enumerate(fx))
    side = f'<line x1="528" x2="528" y1="14" y2="86" stroke="{c["border"]}"/>{rows}' if fx else ''
    return f'''<svg xmlns="http://www.w3.org/2000/svg" width="762" height="100" viewBox="0 0 762 100" font-family='-apple-system,BlinkMacSystemFont,"Segoe UI",Helvetica,Arial,sans-serif'>
<title>IHSG {closes[-1]:,.2f} on {points[-1][0]:%b %d, %Y}: {day:+.2f}% on the day, {period:+.2f}% over three months{"".join(f"; {pair} {now:,.{digits}f} ({change:+.2f}%)" for pair, now, change, digits in fx)}</title>
<defs><linearGradient id="fill" x1="0" x2="0" y1="0" y2="1"><stop offset="0" stop-color="{c["line"]}" stop-opacity="0.28"/><stop offset="1" stop-color="{c["line"]}" stop-opacity="0"/></linearGradient></defs>
<rect x="0.5" y="0.5" width="761" height="99" rx="6" fill="{c["bg"]}" stroke="{c["border"]}"/>
<text x="20" y="30" fill="{c["muted"]}" font-size="12">IHSG · Jakarta Composite</text>
<text x="20" y="60" fill="{c["text"]}" font-size="24" font-weight="600">{closes[-1]:,.2f}</text>
<text x="20" y="84" font-size="12">{delta(day)}<tspan fill="{c["muted"]}"> today</tspan>{delta(period, dx=12)}<tspan fill="{c["muted"]}"> 3M</tspan></text>
<polygon points="{x0},{y1} {line} {x1},{y1}" fill="url(#fill)"/>
<polyline points="{line}" fill="none" stroke="{c["line"]}" stroke-width="2" stroke-linejoin="round" stroke-linecap="round"/>
<circle cx="{xy[-1][0]:.1f}" cy="{xy[-1][1]:.1f}" r="3.5" fill="{c["line"]}" stroke="{c["bg"]}" stroke-width="2"/>
<text x="{x0}" y="90" fill="{c["muted"]}" font-size="10">{points[0][0]:%b %d}</text>
<text x="{x1}" y="90" fill="{c["muted"]}" font-size="10" text-anchor="end">{points[-1][0]:%b %d}</text>
{side}
<text x="742" y="90" fill="{c["muted"]}" font-size="10" text-anchor="end">as of {points[-1][0]:%b %d}</text>
</svg>
'''


def fx_rates():
    """(pair, rate, day change %, decimals) for SGD/IDR, USD/IDR and USD/SGD; empty when Yahoo fails, so the strip still draws."""
    try:
        out = []
        for base, quote, digits in (('SGD', 'IDR', 0), ('USD', 'IDR', 0), ('USD', 'SGD', 4)):
            (_, before), (_, now) = daily_closes(f'{base}{quote}=X', '5d')[-2:]
            out.append((f'{base}/{quote}', now, (now / before - 1) * 100, digits))
        return out
    except Exception as err:
        print(f'fx skipped: {err}')
        return []


def banner_svg(change):
    """The profile banner; its glow, grid and mood line follow the IHSG day change (green when up, red when down)."""
    up = change >= 0
    mood = ['#161b22', '#0e4429', '#006d32', '#26a641', '#39d353'] if up else ['#161b22', '#4c1414', '#8e1b1b', '#da3633', '#ff7b72']
    orange = ['#161b22', '#4a1d05', '#913a05', '#d96a14', '#ff9c47']
    rng = random.Random(7)
    cells = []
    for col in range(11):
        for row in range(7):
            palette = orange if rng.random() > col / 10 else mood
            level = rng.choices(range(5), weights=[3, 2, 2, 2, 1])[0]
            cells.append(f'<rect class="c" style="animation-delay:{(col + row) * 0.05:.2f}s" x="{642 + col * 18}" y="{37 + row * 18}" '
                         f'width="14" height="14" rx="3" fill="{palette[level]}"/>')
    return f'''<svg xmlns="http://www.w3.org/2000/svg" width="880" height="200" viewBox="0 0 880 200">
<title>Iksandi Lojaya: buy low, ship often. IHSG {change:+.2f}% today. Click to open my terminal.</title>
<style>
.c {{ animation: pop .5s ease-out both; transform-box: fill-box; transform-origin: center; }}
@keyframes pop {{ from {{ opacity: 0; transform: scale(.4); }} to {{ opacity: 1; transform: scale(1); }} }}
.caret {{ animation: blink 1.1s steps(1) infinite; }}
@keyframes blink {{ 50% {{ opacity: 0; }} }}
.nudge {{ animation: nudge 1.6s ease-in-out infinite; }}
@keyframes nudge {{ 50% {{ opacity: .35; }} }}
.glow {{ animation: breathe 4s ease-in-out infinite; }}
@keyframes breathe {{ 50% {{ opacity: .55; }} }}
.mono {{ font-family: ui-monospace,SFMono-Regular,Menlo,Consolas,monospace; }}
.sans {{ font-family: -apple-system,BlinkMacSystemFont,"Segoe UI",Helvetica,Arial,sans-serif; }}
</style>
<defs>
<linearGradient id="bg" x1="0" x2="1" y1="0" y2="1"><stop offset="0" stop-color="#0d1117"/><stop offset="1" stop-color="#161b22"/></linearGradient>
<radialGradient id="glow"><stop offset="0" stop-color="{mood[3]}" stop-opacity=".35"/><stop offset="1" stop-color="{mood[3]}" stop-opacity="0"/></radialGradient>
<clipPath id="card"><rect x="0.5" y="0.5" width="879" height="199" rx="7"/></clipPath>
</defs>
<rect x="0.5" y="0.5" width="879" height="199" rx="7" fill="url(#bg)"/>
<ellipse class="glow" cx="740" cy="100" rx="230" ry="150" fill="url(#glow)" clip-path="url(#card)"/>
<rect x="0.5" y="0.5" width="879" height="199" rx="7" fill="none" stroke="#30363d"/>
<text class="mono" x="40" y="62" fill="#7d8590" font-size="14"><tspan fill="#ff9c47">~/lojaya</tspan> <tspan fill="#39d353">❯</tspan> whoami</text>
<text class="sans" x="40" y="114" fill="#e6edf3" font-size="44" font-weight="700">Iksandi Lojaya</text>
<text class="mono" x="40" y="152" fill="#8b949e" font-size="16">buy low, ship often<tspan class="caret" fill="#ff9c47">▍</tspan></text>
{"".join(cells)}
<text class="mono" x="40" y="184" fill="#8b949e" font-size="11"><tspan class="nudge" fill="#ff9c47">↗</tspan> click to open my terminal · try <tspan fill="#e6edf3">market</tspan>, <tspan fill="#e6edf3">grass</tspan>, <tspan fill="#e6edf3">fortune</tspan></text>
<text class="mono" x="836" y="184" fill="#8b949e" font-size="11" text-anchor="end">ihsg <tspan fill="{mood[4]}">{"▲" if up else "▼"} {abs(change):.2f}%</tspan> · {"bull" if up else "bear"} day</text>
</svg>
'''


def market():
    """Redraw the market strip and the banner mood; returns the last IHSG close for the log."""
    points = daily_closes('%5EJKSE', '3mo')
    fx = fx_rates()
    close, change = points[-1][1], (points[-1][1] / points[-2][1] - 1) * 100
    for theme, name in (('dark', 'market'), ('light', 'market-light')):
        with open(f'assets/{name}.svg', 'w', encoding='utf-8') as f:
            f.write(market_svg(points, fx, theme))
    with open('assets/banner.svg', 'w', encoding='utf-8') as f:
        f.write(banner_svg(change))
    SITE['market'] = {'close': close, 'day': change, 'period': (close / points[0][1] - 1) * 100, 'asOf': f'{points[-1][0]:%b %d, %Y}',
                      'closes': [round(c, 2) for _, c in points], 'fx': [{'pair': pair, 'rate': now, 'change': pct, 'digits': digits} for pair, now, pct, digits in fx]}
    return f'{points[-1][1]:,.2f} on {points[-1][0]}'


def contribution_days():
    """(date, count) for each day of the last year from the GitHub contribution calendar, private counts included when the profile shows them."""
    body = json.dumps({'query': CALENDAR_QUERY, 'variables': {'login': os.environ.get('GITHUB_REPOSITORY_OWNER', 'lojaya')}}).encode()
    request = urllib.request.Request(GRAPHQL_URL, data=body, headers={'Authorization': f'bearer {os.environ["GITHUB_TOKEN"]}', 'User-Agent': 'profile-readme'})
    with urllib.request.urlopen(request, timeout=20) as response:
        weeks = json.load(response)['data']['user']['contributionsCollection']['contributionCalendar']['weeks']
    return [(date.fromisoformat(day['date']), day['contributionCount']) for week in weeks for day in week['contributionDays']]


def activity_stats(days):
    """Totals for the card: monthly sums (oldest first), active days, longest streak and the busiest weekday."""
    months = {}
    for day, count in days:
        months[day.replace(day=1)] = months.get(day.replace(day=1), 0) + count
    longest = run = 0
    for _, count in days:
        run = run + 1 if count else 0
        longest = max(longest, run)
    weekdays = [0] * 7
    for day, count in days:
        weekdays[day.weekday()] += count
    return {'total': sum(count for _, count in days), 'months': sorted(months.items())[-12:], 'active': sum(1 for _, count in days if count),
            'longest': longest, 'weekday': ['Mondays', 'Tuesdays', 'Wednesdays', 'Thursdays', 'Fridays', 'Saturdays', 'Sundays'][weekdays.index(max(weekdays))]}


def activity_svg(stats, theme):
    """The GitHub activity card: yearly total, contributions per month as bars, and the habits behind them."""
    c = THEMES[theme]
    x0, x1, base, top = 236, 500, 74, 22
    peak = max(count for _, count in stats['months']) or 1
    width = (x1 - x0 - 4 * (len(stats['months']) - 1)) / len(stats['months'])
    bars = []
    for n, (month, count) in enumerate(stats['months']):
        x = x0 + n * (width + 4)
        h = max(count / peak * (base - top), 1.5 if count else 0)
        r = min(3, h / 2, width / 2)
        bars.append(f'<path d="M{x:.1f},{base} v{-(h - r):.1f} q0,{-r:.1f} {r:.1f},{-r:.1f} h{width - 2 * r:.1f} q{r:.1f},0 {r:.1f},{r:.1f} v{h - r:.1f} z" fill="{c["bar"]}">'
                    f'<title>{month:%b %Y}: {count:,} contributions</title></path>'
                    f'<text x="{x + width / 2:.1f}" y="90" fill="{c["muted"]}" font-size="10" text-anchor="middle">{month.strftime("%b")[0]}</text>')
    rows = [('Active days', f'{stats["active"]}'), ('Longest streak', f'{stats["longest"]} days'), ('Busiest on', stats['weekday'])]
    side = ''.join(f'<text x="552" y="{28 + n * 21}" fill="{c["muted"]}" font-size="12">{label}</text>'
                   f'<text x="742" y="{28 + n * 21}" fill="{c["text"]}" font-size="14" font-weight="600" text-anchor="end">{value}</text>'
                   for n, (label, value) in enumerate(rows))
    return f'''<svg xmlns="http://www.w3.org/2000/svg" width="762" height="100" viewBox="0 0 762 100" font-family='-apple-system,BlinkMacSystemFont,"Segoe UI",Helvetica,Arial,sans-serif'>
<title>{stats["total"]:,} GitHub contributions in the last year; {stats["active"]} active days, longest streak {stats["longest"]} days, busiest on {stats["weekday"]}</title>
<rect x="0.5" y="0.5" width="761" height="99" rx="6" fill="{c["bg"]}" stroke="{c["border"]}"/>
<text x="20" y="30" fill="{c["muted"]}" font-size="12">GitHub · last 12 months</text>
<text x="20" y="60" fill="{c["text"]}" font-size="24" font-weight="600">{stats["total"]:,}</text>
<text x="20" y="84" fill="{c["muted"]}" font-size="12">contributions, incl. private work</text>
<line x1="{x0}" x2="{x1}" y1="{base + 0.5}" y2="{base + 0.5}" stroke="{c["grid"]}"/>
{"".join(bars)}
<line x1="528" x2="528" y1="14" y2="86" stroke="{c["border"]}"/>
{side}
</svg>
'''


def breakout_run(bricks, width=880, floor=136, speed=4.0):
    """Simulate the ball until every brick is broken; the paddle aims each return at the nearest brick left, and a ball stuck without a hit is steered at one. Returns (path of (x, y, step), {brick: step}, steps)."""
    x, y, vx, vy, r = width / 2, floor - 8, 0.0, -speed, 3
    left, hits, path, step, last = dict(bricks), {}, [], 0, 0
    while left and step < 40000:
        if step - last > 400:
            tx, ty = min(left.values(), key=lambda b: math.hypot(b[0] + 6 - x, b[1] + 6 - y))
            dx, dy = tx + 6 - x, ty + 6 - y
            vx, vy, last = speed * dx / math.hypot(dx, dy), speed * dy / math.hypot(dx, dy), step
        x, y = x + vx, y + vy
        if x < 10 + r or x > width - 10 - r:
            vx = -vx
            x = min(max(x, 10 + r), width - 10 - r)
        if y < 8 + r:
            vy = abs(vy)
        if y > floor - r and vy > 0:
            tx, ty = min(left.values(), key=lambda b: abs(b[0] + 6 - x) + abs(b[1] + 6 - y) * 0.3)[:2]
            dx, dy = tx + 6 - x, (ty + 6) - y
            vx, vy = speed * dx / math.hypot(dx, dy), -speed * abs(dy) / math.hypot(dx, dy)
            if abs(vy) < speed * 0.35:
                vy = -speed * 0.35
                vx = math.copysign(math.sqrt(speed ** 2 - vy ** 2), vx)
        for key, (bx, by) in list(left.items()):
            if bx - r <= x <= bx + 12 + r and by - r <= y <= by + 12 + r:
                hits[key], last = step, step
                del left[key]
                if bx <= x <= bx + 12:
                    vy = -vy
                else:
                    vx = -vx
                break
        if step % 3 == 0:
            path.append((x, y, step))
        step += 1
    return path, hits, step


def breakout_svg(days, theme):
    """The contribution calendar as a brick wall: a ball breaks every active day while the paddle keeps it in play, then the year rebuilds and it plays again."""
    dark = theme == 'dark'
    colors = ['#161b22', '#0e4429', '#006d32', '#26a641', '#39d353'] if dark else ['#ebedf0', '#9be9a8', '#40c463', '#30a14e', '#216e39']
    bg, border, ball, paddle = ('#0d1117', '#30363d', '#ff9c47', '#58a6ff') if dark else ('#ffffff', '#d0d7de', '#d96a14', '#0969da')
    busy = sorted(count for _, count in days if count)
    cuts = [busy[int(len(busy) * f)] for f in (.25, .5, .75)] if busy else [0, 0, 0]
    first = days[0][0]
    cells = []
    for day, count in days:
        i = (day - first).days + (first.weekday() + 1) % 7
        cells.append((24 + i // 7 * 15.6, 12 + i % 7 * 15.6, day, count, 0 if not count else 1 + sum(count > cut for cut in cuts)))
    path, hits, steps = breakout_run({n: (x, y) for n, (x, y, _, count, _) in enumerate(cells) if count})
    T = round(steps / 160 + 2.5, 1)
    end = steps / 160 / T
    at = lambda step: f'{step / steps * end:.4f}'
    keys = ';'.join([at(step) for *_, step in path] + [f'{end:.4f}', '1'])
    moves = lambda pts: (f'<animateTransform attributeName="transform" type="translate" dur="{T}s" repeatCount="indefinite" '
                         f'values="{";".join(pts)}" keyTimes="0;{keys[keys.index(";") + 1:]}"/>')
    ball_pts = [f'{x:.1f} {y:.1f}' for x, y, _ in path] + [f'{path[-1][0]:.1f} {path[-1][1]:.1f}'] * 2
    paddle_pts = [f'{min(max(x, 30), 850):.1f} 0' for x, _, _ in path] + [f'{min(max(path[-1][0], 30), 850):.1f} 0'] * 2
    bricks = []
    for n, (x, y, day, count, lv) in enumerate(cells):
        gone = ''
        if n in hits:
            t = float(at(hits[n]))
            gone = (f'<animate attributeName="opacity" dur="{T}s" repeatCount="indefinite" values="1;1;0;0;1" '
                    f'keyTimes="0;{t:.4f};{min(t + .004, .97):.4f};.97;1"/>')
        bricks.append(f'<rect x="{x:.1f}" y="{y:.1f}" width="12" height="12" rx="2.5" fill="{colors[lv]}"><title>{day:%b %d, %Y}: {count} contributions</title>{gone}</rect>')
        if n in hits:
            bricks[-1] = f'<rect x="{x:.1f}" y="{y:.1f}" width="12" height="12" rx="2.5" fill="{colors[0]}"/>' + bricks[-1]
    return f'''<svg xmlns="http://www.w3.org/2000/svg" width="880" height="150" viewBox="0 0 880 150">
<title>My GitHub contributions as a brick wall: a ball breaks all {len(hits)} active days of the last year</title>
<rect x="0.5" y="0.5" width="879" height="149" rx="7" fill="{bg}" stroke="{border}"/>
{"".join(bricks)}
<rect x="-20" y="137" width="40" height="4" rx="2" fill="{paddle}">{moves(paddle_pts)}</rect>
<circle r="3.5" fill="{ball}">{moves(ball_pts)}</circle>
</svg>
'''


def activity():
    """Redraw the GitHub activity card and the brick-wall game; returns the yearly total for the log."""
    days = contribution_days()
    stats = activity_stats(days)
    for theme, suffix in (('dark', ''), ('light', '-light')):
        with open(f'assets/activity{suffix}.svg', 'w', encoding='utf-8') as f:
            f.write(activity_svg(stats, theme))
        with open(f'assets/breakout{suffix}.svg', 'w', encoding='utf-8') as f:
            f.write(breakout_svg(days, theme))
    return f'{stats["total"]:,} contributions'


def words(line):
    """Split a line on spaces into words, each a list of (text, kind) pieces, kind being text or code for `inline code`."""
    out, current = [], []
    for i, part in enumerate(re.split(r'`([^`]*)`', line)):
        for j, piece in enumerate(part.split(' ')):
            if j:
                out.append(current)
                current = []
            if piece:
                current.append((piece, 'code' if i % 2 else 'text'))
    out.append(current)
    return [word for word in out if word]


def terminal_lines(message):
    """Lay a Markdown message out as terminal lines: prose wrapped at WRAP columns, fenced code kept as is."""
    lines = []
    for i, chunk in enumerate(re.split(r'```[a-z]*\n(.*?)\n```', message, flags=re.S)):
        if i % 2:
            if lines and lines[-1]:
                lines.append([])
            lines += [[[(row[k:k + WRAP] or ' ', 'block')]] for row in chunk.split('\n') for k in range(0, max(len(row), 1), WRAP)]
            lines.append([])
            continue
        prose = re.sub(r'\[([^\]]+)\]\(<?[^)>]+>?\)', r'\1', chunk).replace('**', '')
        if not prose.strip():
            continue
        for paragraph in prose.strip('\n').split('\n'):
            line, width = [], 0
            for word in words(paragraph):
                size = sum(len(text) for text, _ in word)
                if line and width + 1 + size > WRAP:
                    lines.append(line)
                    line, width = [], 0
                width += size + (1 if line else 0)
                line.append(word)
            lines.append(line)
    while lines and not lines[-1]:
        lines.pop()
    return lines


def message_svg(message, theme):
    """The message as a slim terminal card that types itself out line by line on load, ending in a blinking caret."""
    c = TERMINAL[theme]
    lines = terminal_lines(message)
    esc = lambda text: html.escape(text, quote=False)
    row = lambda n: 30 + n * 20
    body = []
    for n, line in enumerate(lines):
        spans = [f'<tspan fill="{c["prompt"]}">❯ </tspan>'] if n == 0 else ['  ']
        for k, word in enumerate(line):
            if k:
                spans.append(' ')
            spans += [f'<tspan fill="{c[kind]}">{esc(text)}</tspan>' for text, kind in word]
        if n == len(lines) - 1:
            spans.append(f'<tspan class="caret" fill="{c["code"]}">▍</tspan>')
        body.append(f'<text x="16" y="{row(n)}">{"".join(spans)}</text>')
    height = row(len(lines) - 1) + 18
    typed = [(row(n), 3 + len(' '.join(''.join(text for text, _ in word) for word in line))) for n, line in enumerate(lines)]
    covers, keyframes, clock = [], [], 0.3
    for n, (y, chars) in enumerate(typed):
        duration = chars * 0.018
        keyframes.append(f'@keyframes t{n} {{ to {{ transform: translateX({chars * 7.9:.0f}px); }} }}')
        covers.append(f'<rect x="12" y="{y - 14}" width="745" height="19" fill="{c["bg"]}" '
                      f'style="animation: t{n} {duration:.2f}s steps({chars}) {clock:.2f}s both, gone 0s {clock + duration:.2f}s forwards"/>')
        clock += duration + 0.1
    return f'''<svg xmlns="http://www.w3.org/2000/svg" width="762" height="{height}" viewBox="0 0 762 {height}" font-family="ui-monospace,SFMono-Regular,Menlo,Consolas,monospace" font-size="13" fill="{c["text"]}" xml:space="preserve">
<style>text {{ white-space: pre; }} .caret {{ animation: blink 1.1s steps(1) infinite; }} @keyframes blink {{ 50% {{ opacity: 0; }} }} @keyframes gone {{ to {{ opacity: 0; }} }} {" ".join(keyframes)}</style>
<rect x="0.5" y="0.5" width="761" height="{height - 1}" rx="6" fill="{c["bg"]}" stroke="{c["border"]}"/>
{chr(10).join(body)}
{chr(10).join(covers)}
</svg>
'''


def message_card(message):
    """Write assets/message*.svg for today's message and return the README block that shows it."""
    for theme, name in (('dark', 'message'), ('light', 'message-light')):
        with open(f'assets/{name}.svg', 'w', encoding='utf-8') as f:
            f.write(message_svg(message, theme))
    alt = ' '.join(re.sub(r'```[a-z]*|`|\*\*|\[([^\]]+)\]\(<?[^)>]+>?\)', lambda m: m.group(1) or '', message).split())
    return (f'<picture>\n  <source media="(prefers-color-scheme: light)" srcset="./assets/message-light.svg">\n'
            f'  <img alt="{html.escape(alt)}" src="./assets/message.svg" width="100%">\n</picture>')


def safely(section):
    """Run a network section; an outage leaves it empty (or the old chart in place) instead of failing the daily run."""
    try:
        return section()
    except Exception as err:
        print(f'{section.__name__} skipped: {err}')
        return ''


if __name__ == '__main__':
    now = datetime.now(SGT)
    print('IHSG', safely(market))
    print('GitHub', safely(activity))
    with open('README.template.md', encoding='utf-8') as f:
        out = (f.read()
               .replace('{message}', message_card(message_of_the_day(now.date())))
               .replace('{posts}', safely(latest_posts))
               .replace('{updated}', f'{now:%A, %d %B %Y · %H:%M} SGT'))
    with open('README.md', 'w', encoding='utf-8') as f:
        f.write(out)
    site = {}
    if os.path.exists('docs/data.json'):
        with open('docs/data.json', encoding='utf-8') as f:
            site = json.load(f)
    with open(MESSAGES_FILE, encoding='utf-8') as f:
        site.update(SITE, messages=json.load(f), message=message_of_the_day(now.date()), updated=f'{now:%A, %d %B %Y · %H:%M} SGT')
    with open('docs/data.json', 'w', encoding='utf-8') as f:
        json.dump(site, f, ensure_ascii=False)
