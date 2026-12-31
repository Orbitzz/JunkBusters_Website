"""Market prices for the metal cards and calculator on the scrap metal page.

The scrolling ticker is TradingView's own widget and does not use these.

Gold, silver and copper are live from gold-api.com (free, no key, commercial use
allowed). It has no aluminum, so that is the latest monthly average from the
IMF's public data service, and the page labels it that way.

Nothing here is typed in: a metal with no recent price is left off the page.
"""
import json
import logging
import re
import threading
import time
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime

log = logging.getLogger(__name__)

LB_PER_TONNE = 2204.62262
MAX_AGE = 24 * 3600  # never show a price we last confirmed over a day ago
LIVE_URL = 'https://api.gold-api.com/price/'
ALUMINUM_URL = ('https://api.imf.org/external/sdmx/2.1/data/IMF.RES,PCPS/G001.PALUM.USD.M'
                '?lastNObservations=3')

# key, name, unit, seconds between refreshes, sane price range
METALS = [
    ('copper', 'Copper', 'lb', 60, (1, 30)),
    ('aluminum', 'Aluminum', 'lb', 12 * 3600, (0.3, 10)),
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
    if key == 'aluminum':
        months = re.findall(r'TIME_PERIOD="(\d{4}-M\d{2})" OBS_VALUE="([\d.]+)"', _get(ALUMINUM_URL))
        month, per_tonne = max(months)
        return float(per_tonne) / LB_PER_TONNE, datetime.strptime(month, '%Y-M%m').strftime('%b %Y average')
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
