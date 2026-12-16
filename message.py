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
IHSG_URL = 'https://query1.finance.yahoo.com/v8/finance/chart/%5EJKSE?range=3mo&interval=1d'
SGT = timezone(timedelta(hours=8), 'SGT')
THEMES = {
    'dark': dict(bg='#0d1117', border='#30363d', text='#c9d1d9', muted='#8b949e', grid='#21262d',
                 line='#338ced', up='#3fb950', down='#f85149'),
    'light': dict(bg='#ffffff', border='#d0d7de', text='#1f2328', muted='#656d76', grid='#eaeef2',
                  line='#257de0', up='#1a7f37', down='#cf222e'),
}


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


def ihsg():
    """Redraw assets/ihsg*.svg from three months of daily IHSG closes; returns the last close for the log."""
    result = json.loads(fetch(IHSG_URL))['chart']['result'][0]
    meta = result['meta']
    wib = timezone(timedelta(seconds=meta['gmtoffset']))
    day = lambda t: datetime.fromtimestamp(t, wib).date()
    by_day = {day(t): c for t, c in zip(result['timestamp'], result['indicators']['quote'][0]['close']) if c is not None}
    by_day[day(meta['regularMarketTime'])] = meta['regularMarketPrice']
    points = sorted(by_day.items())
    for theme, name in (('dark', 'ihsg'), ('light', 'ihsg-light')):
        with open(f'assets/{name}.svg', 'w', encoding='utf-8') as f:
            f.write(ihsg_svg(points, theme))
    return f'{points[-1][1]:,.2f} on {points[-1][0]}'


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
               .replace('{message}', message_of_the_day(now.date()))
               .replace('{posts}', safely(latest_posts))
               .replace('{updated}', f'{now:%A, %d %B %Y · %H:%M} SGT'))
    with open('README.md', 'w', encoding='utf-8') as f:
        f.write(out)
