"""Market prices for the metal cards and calculator on the scrap metal page.

The scrolling ticker is TradingView's own widget and does not use these.

Gold, silver and copper are live from gold-api.com (free, no key, commercial use
allowed). It has no aluminum, so aluminum is only on the ticker: the free monthly
average ran about 24% above the live price in Dec 2026.

Nothing here is typed in: a metal with no recent price is left off the page.
"""
import json
import logging
import threading
import time
import urllib.request
from concurrent.futures import ThreadPoolExecutor

log = logging.getLogger(__name__)

MAX_AGE = 24 * 3600  # never show a price we last confirmed over a day ago
LIVE_URL = 'https://api.gold-api.com/price/'

# key, name, unit, seconds between refreshes, sane price range
METALS = [
    ('copper', 'Copper', 'lb', 60, (1, 30)),
    ('silver', 'Silver', 'troy oz', 60, (5, 500)),
    ('gold', 'Gold', 'troy oz', 60, (500, 20000)),
]
SYMBOLS = {'copper': 'HG', 'silver': 'XAG', 'gold': 'XAU'}

_prices = {}   # key -> {'price', 'note', 'at'}
_tried = {}    # key -> time of the last attempt, so a dead source is not hammered
_lock = threading.Lock()


def _get(url):
    req = urllib.request.Request(url, headers={'User-Agent': 'metal-prices/1.0'})
    with urllib.request.urlopen(req, timeout=4) as resp:
        return resp.read().decode()


def _fetch(key):
    return float(json.loads(_get(LIVE_URL + SYMBOLS[key]))['price']), 'live'


def _refresh_one(metal):
    key, _name, _unit, _ttl, (low, high) = metal
    try:
        price, note = _fetch(key)
        if not low < price < high:
            raise ValueError(f'{key} price {price} is outside {low}-{high}')
        _prices[key] = {'price': price, 'note': note, 'at': time.time()}
    except Exception:
        log.exception('metal_prices: could not refresh %s', key)


def _refresh(due):
    with ThreadPoolExecutor(len(due)) as pool:
        list(pool.map(_refresh_one, due))


def get_metal_prices():
    """Prices to show, refreshed when due. Waits only if there is nothing to show yet."""
    now = time.time()
    with _lock:
        # A failed metal is retried after a minute, a fresh one after its own interval.
        due = [m for m in METALS
               if now - _prices.get(m[0], {}).get('at', 0) >= m[3] and now - _tried.get(m[0], 0) >= 60]
        for metal in due:
            _tried[metal[0]] = now
    if due and _prices:
        threading.Thread(target=_refresh, args=(due,), daemon=True).start()
    elif due:
        _refresh(due)
    shown = []
    for key, name, unit, _ttl, _range in METALS:
        p = _prices.get(key)
        if p and time.time() - p['at'] < MAX_AGE:
            shown.append({'key': key, 'name': name, 'unit': unit, 'price': round(p['price'], 2),
                          'label': f"${p['price']:,.2f}", 'note': p['note']})
    return shown
