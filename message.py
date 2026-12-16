import glob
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
                 line='#338ced', up='#3fb950', down='#f85149'),
    'light': dict(bg='#ffffff', border='#d0d7de', text='#1f2328', muted='#656d76', grid='#eaeef2',
                  line='#257de0', up='#1a7f37', down='#cf222e'),
}
TERMINAL = {
    'dark': dict(bg='#0d1117', bar='#161b22', border='#30363d', text='#c9d1d9', muted='#8b949e',
                 code='#ff9c47', block='#79c0ff', prompt='#3fb950'),
    'light': dict(bg='#ffffff', bar='#f6f8fa', border='#d0d7de', text='#1f2328', muted='#656d76',
                  code='#bc4c00', block='#0550ae', prompt='#1a7f37'),
}
WRAP = 84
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
    """Markdown list of the newest English blog posts (Indonesian copies end in /id)."""
    items = [i for i in ET.fromstring(fetch(FEED_URL)).iter('item') if not i.findtext('link').endswith('/id')]
    posts = sorted(((parsedate_to_datetime(i.findtext('pubDate')), i.findtext('title'), i.findtext('link')) for i in items), reverse=True)[:count]
    SITE['posts'] = [{'title': title, 'link': link, 'date': f'{when:%b %d, %Y}'} for when, title, link in posts]
    return '\n'.join(f'- [{title}]({link}) · <sub>{when:%b %d, %Y}</sub>' for when, title, link in posts)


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
    """One compact strip: IHSG close and changes, a 3-month sparkline, and rupiah rates with their day change."""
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
    rows = ''.join(f'<text x="552" y="{36 + n * 24}" fill="{c["muted"]}" font-size="12">{pair}/IDR</text>'
                   f'<text x="672" y="{36 + n * 24}" fill="{c["text"]}" font-size="14" font-weight="600" text-anchor="end">{now:,.0f}</text>'
                   f'<text x="742" y="{36 + n * 24}" font-size="12" text-anchor="end">{delta(change, False)}</text>'
                   for n, (pair, now, change) in enumerate(fx))
    side = f'<line x1="528" x2="528" y1="18" y2="82" stroke="{c["border"]}"/>{rows}' if fx else ''
    return f'''<svg xmlns="http://www.w3.org/2000/svg" width="762" height="100" viewBox="0 0 762 100" font-family='-apple-system,BlinkMacSystemFont,"Segoe UI",Helvetica,Arial,sans-serif'>
<title>IHSG {closes[-1]:,.2f} on {points[-1][0]:%b %d, %Y}: {day:+.2f}% on the day, {period:+.2f}% over three months{"".join(f"; {pair}/IDR {now:,.0f} ({change:+.2f}%)" for pair, now, change in fx)}</title>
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
<text x="742" y="84" fill="{c["muted"]}" font-size="10" text-anchor="end">{"rupiah per unit · " if fx else ""}as of {points[-1][0]:%b %d}</text>
</svg>
'''


def fx_rates():
    """(pair, rate, day change %) for SGD/IDR and USD/IDR; empty when Yahoo fails, so the strip still draws."""
    try:
        out = []
        for pair in ('SGD', 'USD'):
            (_, before), (_, now) = daily_closes(f'{pair}IDR=X', '5d')[-2:]
            out.append((pair, now, (now / before - 1) * 100))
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
<title>Iksandi Lojaya: buy low, ship often. IHSG {change:+.2f}% today.</title>
<style>
.c {{ animation: pop .5s ease-out both; transform-box: fill-box; transform-origin: center; }}
@keyframes pop {{ from {{ opacity: 0; transform: scale(.4); }} to {{ opacity: 1; transform: scale(1); }} }}
.caret {{ animation: blink 1.1s steps(1) infinite; }}
@keyframes blink {{ 50% {{ opacity: 0; }} }}
.glow {{ animation: breathe 4s ease-in-out infinite; }}
@keyframes breathe {{ 50% {{ opacity: .55; }} }}
.mono {{ font-family: ui-monospace,SFMono-Regular,Menlo,Consolas,monospace; }}
.sans {{ font-family: -apple-system,BlinkMacSystemFont,"Segoe UI",Helvetica,Arial,sans-serif; }}
</style>
<defs>
<linearGradient id="bg" x1="0" x2="1" y1="0" y2="1"><stop offset="0" stop-color="#0d1117"/><stop offset="1" stop-color="#161b22"/></linearGradient>
<radialGradient id="glow"><stop offset="0" stop-color="{mood[3]}" stop-opacity=".35"/><stop offset="1" stop-color="{mood[3]}" stop-opacity="0"/></radialGradient>
<clipPath id="card"><rect x="1" y="1" width="878" height="198" rx="12"/></clipPath>
</defs>
<rect x="1" y="1" width="878" height="198" rx="12" fill="url(#bg)"/>
<ellipse class="glow" cx="740" cy="100" rx="230" ry="150" fill="url(#glow)" clip-path="url(#card)"/>
<rect x="1" y="1" width="878" height="198" rx="12" fill="none" stroke="#30363d"/>
<text class="mono" x="40" y="62" fill="#7d8590" font-size="14"><tspan fill="#ff9c47">~/lojaya</tspan> <tspan fill="#39d353">❯</tspan> whoami</text>
<text class="sans" x="40" y="114" fill="#e6edf3" font-size="44" font-weight="700">Iksandi Lojaya</text>
<text class="mono" x="40" y="152" fill="#8b949e" font-size="16">buy low, ship often<tspan class="caret" fill="#ff9c47">▍</tspan></text>
{"".join(cells)}
<text class="mono" x="836" y="184" fill="#8b949e" font-size="11" text-anchor="end">ihsg <tspan fill="{mood[4]}">{"▲" if up else "▼"} {abs(change):.2f}%</tspan> · {"bull" if up else "bear"} day</text>
</svg>
'''


def latest_tokens():
    """(date, tokens) of the most recent day in the grass ledgers, summed over machines."""
    days = {}
    for path in glob.glob('grass/*.json'):
        with open(path, encoding='utf-8') as f:
            for day, tokens in json.load(f).items():
                days[day] = days.get(day, 0) + tokens
    return max(days.items()) if days else ('', 0)


def art_svg(seed, up, caption):
    """A flow-field drawing unique to `seed`: strokes follow a seeded field of sines and draw themselves on load."""
    rng = random.Random(seed)
    width, height = 762, 150
    f = [rng.uniform(0.004, 0.02) for _ in range(3)]
    phase = [rng.uniform(0, math.tau) for _ in range(3)]
    swirl = rng.uniform(0.8, 2.2)
    angle = lambda x, y: swirl * (math.sin(x * f[0] + phase[0]) + math.cos(y * f[1] * 3 + phase[1]) + math.sin((x + y) * f[2] + phase[2]))
    palette = ['#ff9c47', '#d96a14', '#913a05', '#58a6ff'] + (['#39d353', '#26a641'] if up else ['#ff7b72', '#da3633'])
    strokes = []
    for n in range(110):
        x, y = rng.uniform(-20, width), rng.uniform(0, height)
        points = []
        for _ in range(26):
            points.append(f'{x:.1f},{y:.1f}')
            a = angle(x, y)
            x, y = x + math.cos(a) * 7, y + math.sin(a) * 7
        strokes.append(f'<polyline points="{" ".join(points)}" pathLength="1" stroke="{rng.choice(palette)}" stroke-width="{rng.uniform(0.8, 3.2):.1f}" '
                       f'stroke-opacity="{rng.uniform(0.35, 0.9):.2f}" style="animation-delay:{n * 0.012:.2f}s"/>')
    return f'''<svg xmlns="http://www.w3.org/2000/svg" width="{width}" height="{height}" viewBox="0 0 {width} {height}">
<title>Today's generative art. {html.escape(caption)}</title>
<style>polyline {{ fill: none; stroke-linecap: round; stroke-linejoin: round; stroke-dasharray: 1; stroke-dashoffset: 1; animation: draw 1.6s ease-out forwards; }} @keyframes draw {{ to {{ stroke-dashoffset: 0; }} }}</style>
<defs><clipPath id="card"><rect x="0.5" y="0.5" width="{width - 1}" height="{height - 1}" rx="8"/></clipPath>
<linearGradient id="bg" x1="0" x2="1" y1="0" y2="1"><stop offset="0" stop-color="#0d1117"/><stop offset="1" stop-color="#161b22"/></linearGradient></defs>
<rect x="0.5" y="0.5" width="{width - 1}" height="{height - 1}" rx="8" fill="url(#bg)"/>
<g clip-path="url(#card)">{"".join(strokes)}</g>
<rect x="0.5" y="0.5" width="{width - 1}" height="{height - 1}" rx="8" fill="none" stroke="#30363d"/>
<rect x="{width - 24 - len(caption) * 6.1:.0f}" y="{height - 24}" width="{len(caption) * 6.1 + 18:.0f}" height="18" rx="4" fill="#0d1117" fill-opacity=".85"/>
<text x="{width - 12}" y="{height - 11}" fill="#8b949e" font-size="10" text-anchor="end" font-family="ui-monospace,SFMono-Regular,Menlo,Consolas,monospace">{html.escape(caption)}</text>
</svg>
'''


def market():
    """Redraw the market strip, the banner mood and today's art; returns the last IHSG close for the log."""
    points = daily_closes('%5EJKSE', '3mo')
    fx = fx_rates()
    for theme, name in (('dark', 'market'), ('light', 'market-light')):
        with open(f'assets/{name}.svg', 'w', encoding='utf-8') as f:
            f.write(market_svg(points, fx, theme))
    with open('assets/banner.svg', 'w', encoding='utf-8') as f:
        f.write(banner_svg((points[-1][1] / points[-2][1] - 1) * 100))
    day, tokens = latest_tokens()
    close, change = points[-1][1], (points[-1][1] / points[-2][1] - 1) * 100
    rate = fx[0][1] if fx else 0
    caption = f'seeded by IHSG {close:,.0f} · SGD/IDR {rate:,.0f} · {tokens / 1e9:.1f}b tokens on {day[5:]}'
    with open('assets/art.svg', 'w', encoding='utf-8') as f:
        f.write(art_svg(f'{points[-1][0]}|{close:.2f}|{rate:.2f}|{tokens}', change >= 0, caption))
    SITE['market'] = {'close': close, 'day': change, 'period': (close / points[0][1] - 1) * 100, 'asOf': f'{points[-1][0]:%b %d, %Y}',
                      'closes': [round(c, 2) for _, c in points], 'fx': [{'pair': pair, 'rate': now, 'change': pct} for pair, now, pct in fx]}
    return f'{points[-1][1]:,.2f} on {points[-1][0]}'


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
    """The message drawn as a terminal window running `fortune`, typed out line by line on load."""
    c = TERMINAL[theme]
    lines = terminal_lines(message)
    esc = lambda text: html.escape(text, quote=False)
    row = lambda n: 78 + n * 20
    body = []
    for n, line in enumerate(lines):
        spans = []
        for k, word in enumerate(line):
            if k:
                spans.append(' ')
            spans += [f'<tspan fill="{c[kind]}">{esc(text)}</tspan>' for text, kind in word]
        body.append(f'<text x="24" y="{row(n + 2)}">{"".join(spans)}</text>')
    height = row(len(lines) + 3) + 18
    typed = [(row(0), 9)] + [(row(n + 2), len(' '.join(''.join(text for text, _ in word) for word in line))) for n, line in enumerate(lines)]
    typed.append((row(len(lines) + 3), 3))
    covers, keyframes, clock = [], [], 0.4
    for n, (y, chars) in enumerate(typed):
        duration = max(chars, 1) * 0.02
        keyframes.append(f'@keyframes t{n} {{ to {{ transform: translateX({chars * 7.9:.0f}px); }} }}')
        covers.append(f'<rect x="20" y="{y - 14}" width="740" height="19" fill="{c["bg"]}" '
                      f'style="animation: t{n} {duration:.2f}s steps({max(chars, 1)}) {clock:.2f}s both, gone 0s {clock + duration:.2f}s forwards"/>')
        clock += duration + 0.12
    return f'''<svg xmlns="http://www.w3.org/2000/svg" width="762" height="{height}" viewBox="0 0 762 {height}" font-family="ui-monospace,SFMono-Regular,Menlo,Consolas,monospace" font-size="13" fill="{c["text"]}" xml:space="preserve">
<style>text {{ white-space: pre; }} .caret {{ animation: blink 1.1s steps(1) infinite; }} @keyframes blink {{ 50% {{ opacity: 0; }} }} @keyframes gone {{ to {{ opacity: 0; }} }} {" ".join(keyframes)}</style>
<rect x="0.5" y="0.5" width="761" height="{height - 1}" rx="8" fill="{c["bg"]}" stroke="{c["border"]}"/>
<path d="M0.5 32.5V8.5a8 8 0 0 1 8-8h745a8 8 0 0 1 8 8v24z" fill="{c["bar"]}" stroke="{c["border"]}"/>
<circle cx="20" cy="16.5" r="6" fill="#ff5f57"/><circle cx="40" cy="16.5" r="6" fill="#febc2e"/><circle cx="60" cy="16.5" r="6" fill="#28c840"/>
<text x="381" y="21" fill="{c["muted"]}" font-size="12" text-anchor="middle">message of the day — fortune</text>
<text x="24" y="{row(0)}"><tspan fill="{c["prompt"]}">❯</tspan> fortune</text>
{chr(10).join(body)}
<text x="24" y="{row(len(lines) + 3)}"><tspan fill="{c["prompt"]}">❯</tspan> <tspan class="caret" fill="{c["code"]}">▍</tspan></text>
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
            f'  <img alt="{html.escape(alt)}" src="./assets/message.svg">\n</picture>')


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
