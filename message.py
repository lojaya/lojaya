import json
import os
import random
import urllib.request
import xml.etree.ElementTree as ET
from datetime import datetime, timedelta, timezone
from email.utils import parsedate_to_datetime

MESSAGES_DIR = 'messages'
FEED_URL = 'https://iksandi.com/rss.xml'
IHSG_URL = 'https://query1.finance.yahoo.com/v8/finance/chart/%5EJKSE?range=1mo&interval=1d'
SPARKS = '▁▂▃▄▅▆▇█'


def fetch(url):
    """Fetch a URL with a browser-like User-Agent and a short timeout."""
    req = urllib.request.Request(url, headers={'User-Agent': 'Mozilla/5.0'})
    with urllib.request.urlopen(req, timeout=15) as res:
        return res.read()


def latest_posts(count=3):
    """Markdown list of the newest English blog posts from the RSS feed (Indonesian copies end in /id)."""
    items = [i for i in ET.fromstring(fetch(FEED_URL)).iter('item') if not i.findtext('link').endswith('/id')]
    posts = sorted(
        ((parsedate_to_datetime(i.findtext('pubDate')), i.findtext('title'), i.findtext('link')) for i in items),
        reverse=True,
    )[:count]
    return '\n'.join(f'- [{title}]({link}) · {date:%b %d, %Y}' for date, title, link in posts)


def ihsg():
    """One line with the last IHSG close, day change and a one-month sparkline."""
    result = json.loads(fetch(IHSG_URL))['chart']['result'][0]
    meta = result['meta']
    wib = timezone(timedelta(seconds=meta['gmtoffset']))
    day = lambda t: datetime.fromtimestamp(t, wib).date()
    by_day = {day(t): c for t, c in zip(result['timestamp'], result['indicators']['quote'][0]['close']) if c is not None}
    by_day[day(meta['regularMarketTime'])] = meta['regularMarketPrice']
    as_of = max(by_day)
    closes = [by_day[d] for d in sorted(by_day)]
    change = (closes[-1] / closes[-2] - 1) * 100
    low, high = min(closes), max(closes)
    spark = ''.join(SPARKS[round((c - low) / ((high - low) or 1) * (len(SPARKS) - 1))] for c in closes)
    arrow = '🟢 ▲' if change >= 0 else '🔴 ▼'
    return f'**IHSG** `{closes[-1]:,.2f}` {arrow} {abs(change):.2f}% · 1M `{spark}` · close of {as_of:%b %d}'


def safely(section):
    """Run a network section; an outage leaves it empty instead of failing the daily run."""
    try:
        return section()
    except Exception as err:
        print(f'{section.__name__} skipped: {err}')
        return ''


if __name__ == '__main__':
    paths = [os.path.join(root, fn)
             for root, _, files in os.walk(MESSAGES_DIR)
             for fn in files]
    if not paths:
        raise SystemExit(f'no messages in {MESSAGES_DIR}/')

    with (
        open('README.template.md', encoding='utf-8') as templf,
        open(random.choice(paths), encoding='utf-8') as randf,
    ):
        out = (templf.read()
               .replace('{message}', randf.read())
               .replace('{posts}', safely(latest_posts))
               .replace('{ihsg}', safely(ihsg))
               .replace('{utcDateTime}', datetime.now(timezone.utc).isoformat(timespec='seconds')))

    with open('README.md', 'w', encoding='utf-8') as f:
        f.write(out)
