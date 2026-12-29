"""Ping Bing IndexNow so new and updated pages get crawled within hours."""
import json
import os
import urllib.request
import urllib.error

SITE_BASE = 'https://www.junkbustershauling.com'

# api.indexnow.org distributes to Bing, Yandex, Naver, Seznam, and Brave
INDEXNOW_ENDPOINTS = [
    'https://api.indexnow.org/indexnow',
    'https://www.bing.com/indexnow',
]


def ping(urls=None):
    """
    Submit URLs to IndexNow. If urls is None, submits the sitemap page list.
    Returns True on success.
    """
    key = os.environ.get('INDEXNOW_KEY')
    if not key:
        return False
    key_location = f'{SITE_BASE}/{key}.txt'

    if urls is None:
        urls = _default_urls()

    urls = [u if u.startswith('http') else f'{SITE_BASE}{u}' for u in urls]

    body = json.dumps({
        'host': 'www.junkbustershauling.com',
        'key': key,
        'keyLocation': key_location,
        'urlList': urls[:100],
    }).encode()

    success = False
    for endpoint in INDEXNOW_ENDPOINTS:
        try:
            req = urllib.request.Request(endpoint, data=body, method='POST')
            req.add_header('Content-Type', 'application/json')
            with urllib.request.urlopen(req, timeout=10) as resp:
                if resp.status in (200, 202):
                    success = True
        except urllib.error.HTTPError as e:
            if e.code in (200, 202):
                success = True
        except Exception:
            pass
    return success


def _default_urls():
    """Every page in the live sitemap, so removed pages can never linger here."""
    from website.models import BlogPost
    from website.views import CITY_PAGES, SERVICES
    core = ['/', '/services/', '/areas-we-serve/', '/pricing/', '/faq/', '/blog/', '/llms.txt']
    blog = BlogPost.objects.filter(is_live=True).values_list('slug', flat=True)
    return (core
            + [f'/{slug}/' for slug in SERVICES]
            + [f"/{city['slug']}/" for city in CITY_PAGES.values()]
            + [f'/blog/{slug}/' for slug in blog])
