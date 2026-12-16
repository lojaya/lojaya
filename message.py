import html
import json
import random
import re
import urllib.request
import xml.etree.ElementTree as ET
from datetime import date, datetime, timedelta, timezone
from email.utils import parsedate_to_datetime
from urllib.parse import urljoin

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


def cover(link, description):
    """The post's og:image, else the first image in its RSS body, else none."""
    page = fetch(link).decode('utf-8', 'replace')
    found = re.search(r'<meta property="og:image" content="([^"]+)"', page) or re.search(r'<img src="([^"]+)"', description)
    return urljoin(link, html.unescape(found.group(1))) if found else ''


def latest_posts(count=3):
    """HTML table of cards for the newest English blog posts (Indonesian copies end in /id)."""
    items = [i for i in ET.fromstring(fetch(FEED_URL)).iter('item') if not i.findtext('link').endswith('/id')]
    posts = sorted(
        ((parsedate_to_datetime(i.findtext('pubDate')), i.findtext('title'), i.findtext('link'), i.findtext('description') or '')
         for i in items),
        reverse=True,
    )[:count]
    images, titles = [], []
    for when, title, link, description in posts:
        img = cover(link, description)
        images.append(f'<td width="33%" valign="top"><a href="{link}"><img src="{img}" alt="" width="260"></a></td>' if img
                      else '<td width="33%"></td>')
        titles.append(f'<td valign="top"><a href="{link}"><b>{html.escape(title)}</b></a><br><sub>{when:%b %d, %Y}</sub></td>')
    return f'<table>\n<tr>{"".join(images)}</tr>\n<tr>{"".join(titles)}</tr>\n</table>'


def ihsg_svg(points, theme):
    """Line chart of IHSG closes: last close, day and period change, high/low guides and month ticks."""
    c = THEMES[theme]
    width, height = 762, 220
    x0, x1, y0, y1 = 24, 680, 100, 182
    closes = [close for _, close in points]
    low, high = min(closes), max(closes)
    span = (high - low) or 1
    y_of = lambda value: y1 - (value - low) / span * (y1 - y0)
    xy = [(x0 + i * (x1 - x0) / (len(points) - 1), y_of(close)) for i, close in enumerate(closes)]
    line = ' '.join(f'{x:.1f},{y:.1f}' for x, y in xy)
    day = (closes[-1] / closes[-2] - 1) * 100
    period = (closes[-1] / closes[0] - 1) * 100
    delta = lambda pct, label: (f'<tspan fill="{c["up"] if pct >= 0 else c["down"]}">{"▲" if pct >= 0 else "▼"} {abs(pct):.2f}%</tspan>'
                                f'<tspan fill="{c["muted"]}"> {label}</tspan>')
    guide = lambda value: (f'<line x1="{x0}" x2="{x1}" y1="{y_of(value):.1f}" y2="{y_of(value):.1f}" stroke="{c["grid"]}" stroke-dasharray="3 3"/>'
                           f'<text x="{x1 + 10}" y="{y_of(value) + 4:.1f}" fill="{c["muted"]}" font-size="11">{value:,.0f}</text>')
    ticks = ''.join(f'<line x1="{xy[i][0]:.1f}" x2="{xy[i][0]:.1f}" y1="{y1}" y2="{y1 + 4}" stroke="{c["border"]}"/>'
                    f'<text x="{xy[i][0]:.1f}" y="200" fill="{c["muted"]}" font-size="11" text-anchor="middle">{d:%b}</text>'
                    for i, (d, _) in enumerate(points) if i and d.month != points[i - 1][0].month)
    last_x, last_y = xy[-1]
    return f'''<svg xmlns="http://www.w3.org/2000/svg" width="{width}" height="{height}" viewBox="0 0 {width} {height}" font-family='-apple-system,BlinkMacSystemFont,"Segoe UI",Helvetica,Arial,sans-serif'>
<title>IHSG closed at {closes[-1]:,.2f} on {points[-1][0]:%b %d, %Y}: {day:+.2f}% on the day, {period:+.2f}% over three months</title>
<defs><linearGradient id="fill" x1="0" x2="0" y1="0" y2="1"><stop offset="0" stop-color="{c["line"]}" stop-opacity="0.28"/><stop offset="1" stop-color="{c["line"]}" stop-opacity="0"/></linearGradient></defs>
<rect width="{width}" height="{height}" fill="{c["bg"]}"/>
<text x="8" y="26" fill="{c["text"]}" font-size="14">IHSG · Jakarta Composite Index · last 3 months</text>
<rect x="8" y="40" width="746" height="172" rx="6" ry="6" fill="{c["bg"]}" stroke="{c["border"]}"/>
<text x="24" y="80" fill="{c["text"]}" font-size="28" font-weight="600">{closes[-1]:,.2f}</text>
<text x="190" y="66" font-size="13">{delta(day, "today")}</text>
<text x="190" y="84" font-size="13">{delta(period, "3 months")}</text>
<text x="738" y="66" fill="{c["muted"]}" font-size="12" text-anchor="end">as of {points[-1][0]:%b %d, %Y}</text>
{guide(high)}{guide(low)}
<polygon points="{x0},{y1} {line} {x1},{y1}" fill="url(#fill)"/>
<polyline points="{line}" fill="none" stroke="{c["line"]}" stroke-width="2" stroke-linejoin="round" stroke-linecap="round"/>
<circle cx="{last_x:.1f}" cy="{last_y:.1f}" r="4" fill="{c["line"]}" stroke="{c["bg"]}" stroke-width="2"/>
<line x1="{x0}" x2="{x1}" y1="{y1}" y2="{y1}" stroke="{c["border"]}"/>
{ticks}
</svg>
'''


def daily_closes(symbol, span):
    """Sorted (date, close) pairs from Yahoo, with the live price standing in for today's close."""
    result = json.loads(fetch(CHART_URL.format(symbol, span)))['chart']['result'][0]
    meta = result['meta']
    local = timezone(timedelta(seconds=meta['gmtoffset']))
    day = lambda t: datetime.fromtimestamp(t, local).date()
    by_day = {day(t): c for t, c in zip(result['timestamp'], result['indicators']['quote'][0]['close']) if c is not None}
    by_day[day(meta['regularMarketTime'])] = meta['regularMarketPrice']
    return sorted(by_day.items())


def ihsg():
    """Redraw assets/ihsg*.svg from three months of daily IHSG closes; returns the last close for the log."""
    points = daily_closes('%5EJKSE', '3mo')
    for theme, name in (('dark', 'ihsg'), ('light', 'ihsg-light')):
        with open(f'assets/{name}.svg', 'w', encoding='utf-8') as f:
            f.write(ihsg_svg(points, theme))
    return f'{points[-1][1]:,.2f} on {points[-1][0]}'


def rates():
    """One line with SGD/IDR and USD/IDR and their day change."""
    parts = []
    for pair in ('SGD', 'USD'):
        (_, before), (_, now) = daily_closes(f'{pair}IDR=X', '5d')[-2:]
        change = (now / before - 1) * 100
        parts.append(f'**{pair}/IDR** `{now:,.0f}` {"▲" if change >= 0 else "▼"} {abs(change):.2f}%')
    return ' · '.join(parts) + ' · day change'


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
    """The message drawn as a terminal window running `fortune`."""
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
    return f'''<svg xmlns="http://www.w3.org/2000/svg" width="762" height="{height}" viewBox="0 0 762 {height}" font-family="ui-monospace,SFMono-Regular,Menlo,Consolas,monospace" font-size="13" fill="{c["text"]}" xml:space="preserve">
<style>text {{ white-space: pre; }} .caret {{ animation: blink 1.1s steps(1) infinite; }} @keyframes blink {{ 50% {{ opacity: 0; }} }}</style>
<rect x="0.5" y="0.5" width="761" height="{height - 1}" rx="8" fill="{c["bg"]}" stroke="{c["border"]}"/>
<path d="M0.5 32.5V8.5a8 8 0 0 1 8-8h745a8 8 0 0 1 8 8v24z" fill="{c["bar"]}" stroke="{c["border"]}"/>
<circle cx="20" cy="16.5" r="6" fill="#ff5f57"/><circle cx="40" cy="16.5" r="6" fill="#febc2e"/><circle cx="60" cy="16.5" r="6" fill="#28c840"/>
<text x="381" y="21" fill="{c["muted"]}" font-size="12" text-anchor="middle">message of the day — fortune</text>
<text x="24" y="{row(0)}"><tspan fill="{c["prompt"]}">❯</tspan> fortune</text>
{chr(10).join(body)}
<text x="24" y="{row(len(lines) + 3)}"><tspan fill="{c["prompt"]}">❯</tspan> <tspan class="caret" fill="{c["code"]}">▍</tspan></text>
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
    print('IHSG', safely(ihsg))
    with open('README.template.md', encoding='utf-8') as f:
        out = (f.read()
               .replace('{message}', message_card(message_of_the_day(now.date())))
               .replace('{rates}', safely(rates))
               .replace('{posts}', safely(latest_posts))
               .replace('{updated}', f'{now:%A, %d %B %Y · %H:%M} SGT'))
    with open('README.md', 'w', encoding='utf-8') as f:
        f.write(out)
