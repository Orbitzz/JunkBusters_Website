import json
from unittest import mock

from django.test import TestCase, override_settings

from website.models import BookingRequest


@override_settings(RATELIMIT_ENABLE=False)
class QuoteSavesLongDescriptionTests(TestCase):
    """Sentry JUNKBUSTERS-9: service_type + ' - ' + description went into a
    CharField(200); long descriptions raised DataError and the lead was never
    saved on the site (it still reached OmniHQ and email)."""

    @mock.patch('website.views.verify_turnstile', return_value=True)
    @mock.patch('website.views._post_to_fc')
    @mock.patch('website.views.notify_lead')
    def test_long_description_still_saves(self, _notify, _fc, _ts):
        from website.forms import SERVICE_CHOICES
        long_text = 'Old couch, two mattresses and a broken treadmill in the basement. ' * 8
        r = self.client.post('/quote/', {
            'first_name': 'Pat', 'last_name': 'Lee', 'email': 'pat@example.com', 'phone': '6155550100',
            'service_type': SERVICE_CHOICES[1][0], 'address': ('1428 Maple Ridge Drive, Building C ' * 7)[:240],
            'city': 'Springfield', 'state': 'TN', 'zip_code': '37172', 'description': long_text,
        }, HTTP_CF_CONNECTING_IP='203.0.113.9')
        self.assertIn(r.status_code, (200, 302))
        b = BookingRequest.objects.get(email='pat@example.com')
        self.assertLessEqual(len(b.service_requested), 200)
        self.assertLessEqual(len(b.address), 200)
        self.assertEqual(b.notes, long_text.strip())  # full description kept


class OmniHQCallsIdentifyThemselvesTests(TestCase):
    """Cloudflare 403s the default Python-urllib User-Agent; every OmniHQ call must send ours
    and go to OMNIHQ_EMBED_URL (https in prod), never a hard-coded http://host:8000."""

    def _capture(self):
        from unittest import mock
        seen = []

        class _Resp:
            status = 200
            def read(self):
                return b'{"success": true, "messages": []}'
            def __enter__(self):
                return self
            def __exit__(self, *a):
                return False

        def fake_urlopen(req, timeout=None):
            seen.append(req)
            return _Resp()
        return seen, mock.patch('urllib.request.urlopen', side_effect=fake_urlopen)

    def test_all_embed_calls_send_named_user_agent_to_configured_url(self):
        from django.test import override_settings
        from django.test.client import RequestFactory
        from website import views
        from website.omnihq_client import USER_AGENT
        seen, patcher = self._capture()
        url = 'https://ohq.example/marketing/api/embed/{endpoint}/'
        with override_settings(OMNIHQ_EMBED_URL=url), patcher:
            views._call_fc('availability', {'month': '2026-11'})
            views._post_to_fc('quote', {'name': 'x'})
            views._call_fc_multipart('chat', {'name': 'x'}, {'attachment': ('a.png', b'123', 'image/png')})
            views.chat_poll(RequestFactory().get('/api/chat/poll/', {'thread_id': '5'}))
        self.assertEqual(len(seen), 4)
        for req in seen:
            self.assertEqual(req.get_header('User-agent'), USER_AGENT)
            self.assertTrue(req.full_url.startswith('https://ohq.example/marketing/api/embed/'), req.full_url)
        self.assertIn('/embed/chat/poll/?', seen[3].full_url)


class ReferralSpamGateTests(TestCase):
    def _post(self, **kw):
        data = {'referrer_first_name': 'Jane', 'referrer_last_name': 'Doe', 'referrer_email': 'jane@example.com',
                'referrer_phone': '6155550142', 'referred_name': 'Bob Smith', 'referred_phone': '6155550199',
                'referred_email': 'bob@example.com'}
        data.update(kw)
        return self.client.post('/referral/', data)

    def test_random_bot_names_never_reach_omnihq(self):
        with mock.patch('website.views.verify_turnstile', return_value=True), \
             mock.patch('website.views._post_to_fc') as fwd:
            r = self._post(referrer_first_name='OZQSOZJzHyxxnfQjqrdfwpq', referred_name='pXJfFSpnKPTdrTNrTBd')
            self.assertEqual(r.status_code, 200)
            fwd.assert_not_called()

    def test_honeypot_and_failed_turnstile_blocked(self):
        with mock.patch('website.views.verify_turnstile', return_value=True), mock.patch('website.views._post_to_fc') as fwd:
            self._post(website_url='http://spam')
            fwd.assert_not_called()
        with mock.patch('website.views.verify_turnstile', return_value=False), mock.patch('website.views._post_to_fc') as fwd:
            self._post()
            fwd.assert_not_called()

    def test_real_referral_forwarded(self):
        with mock.patch('website.views.verify_turnstile', return_value=True), mock.patch('website.views._post_to_fc') as fwd:
            self._post(referrer_first_name='McKenzie', referred_name='DeShawn MacDonald')
            fwd.assert_called_once()


class GoogleReviewsSourceTests(TestCase):
    """The reviews count froze for months because the code called two Google
    hosts that 404 and swallowed the error. Pin the working hosts and require
    failures to be logged."""

    def test_uses_working_hosts_and_api_total(self):
        from website import google_reviews as gr
        urls = []

        def fake_get(url, token):
            urls.append(url)
            if 'accountmanagement' in url:
                return {'accounts': [{'name': 'accounts/1'}]}
            if '/locations?' in url:
                return {'locations': [{'name': 'locations/2'}]}
            return {'totalReviewCount': 207, 'averageRating': 4.9,
                    'reviews': [{'starRating': 'FOUR', 'comment': 'Good', 'createTime': '2026-12-22T00:00:00Z'}]}

        with mock.patch.object(gr, '_api_get', side_effect=fake_get), \
                mock.patch.object(gr, '_load_ids', return_value=(None, None)), \
                mock.patch.object(gr, '_save_ids'):
            reviews, summary = gr._fetch_business_profile_reviews('t')
        self.assertEqual(summary, {'rating': 4.9, 'total': 207})
        self.assertEqual(reviews[0]['rating'], 4)
        self.assertTrue(urls[1].startswith('https://mybusinessbusinessinformation.googleapis.com/v1/accounts/1/locations?'))
        self.assertTrue(urls[2].startswith('https://mybusiness.googleapis.com/v4/accounts/1/locations/2/reviews?'))

    def test_failure_is_logged(self):
        from website import google_reviews as gr
        with mock.patch.object(gr, '_load_ids', return_value=('accounts/1', 'locations/2')), \
                mock.patch.object(gr, '_api_get', side_effect=OSError('404')), \
                self.assertLogs('website.google_reviews', level='ERROR'):
            self.assertEqual(gr._fetch_business_profile_reviews('t'), (None, None))


class DiscontinuedServicesTests(TestCase):
    GONE = ['residential-cleaning', 'recurring-maid-services', 'air-bnb-cleaning',
            'move-out-deep-cleaning', 'dump-trailer-rental']

    def setUp(self):
        for target in ('website.views._post_to_fc', 'website.google_reviews.get_reviews'):
            p = mock.patch(target, return_value=([], False))
            p.start()
            self.addCleanup(p.stop)

    def test_removed_pages_redirect_in_one_hop(self):
        for slug in self.GONE:
            r = self.client.get(f'/{slug}/')
            self.assertEqual(r.status_code, 301, slug)
            self.assertEqual(self.client.get(r['Location']).status_code, 200, slug)

    def test_every_sitemap_page_renders_without_stale_links_or_prices(self):
        import re
        xml = self.client.get('/sitemap.xml').content.decode()
        paths = re.findall(r'<loc>https://www\.junkbustershauling\.com(.*?)</loc>', xml) + ['/llms.txt']
        self.assertGreater(len(paths), 30)
        for path in paths:
            r = self.client.get(path)
            self.assertEqual(r.status_code, 200, path)
            html = r.content.decode()
            for slug in self.GONE:
                self.assertNotIn(f'/{slug}/', html, path)
            for stale in ('$75–$600', '$75 to $600', 'starts at $75', '$210', '$525', '$710', '$699', '$450 flat'):
                self.assertNotIn(stale, html, path)


@override_settings(RATELIMIT_ENABLE=False, TURNSTILE_SITEKEY='site-key')
class CityPageFormTests(TestCase):
    """The city-page message form posts to /quote/. It used to send a
    service_type that was not a valid choice and no Turnstile token, so every
    submission bounced to an error page instead of becoming a lead."""

    @mock.patch('website.google_reviews.get_reviews', return_value=([], False))
    @mock.patch('website.views.verify_turnstile', return_value=True)
    @mock.patch('website.views._post_to_fc')
    @mock.patch('website.views.notify_lead')
    def test_city_form_as_rendered_becomes_a_lead(self, notify, _fc, _ts, _rev):
        import re
        html = self.client.get('/junk-removal-white-house-tn/').content.decode()
        form = re.search(r'<form[^>]*action="/quote/" class="inquire-form".*?</form>', html, re.S).group(0)
        self.assertIn('cf-turnstile', form)
        data = dict(re.findall(r'type="hidden" name="(\w+)" value="([^"]*)"', form))
        data.update(first_name='Pat', phone='6155550100', email='pat.city@example.com',
                    description='Couch and a broken dryer in the garage.')
        r = self.client.post('/quote/', data, HTTP_CF_CONNECTING_IP='203.0.113.9')
        self.assertEqual(r.status_code, 302)
        b = BookingRequest.objects.get(email='pat.city@example.com')
        self.assertFalse(b.is_spam, b.spam_reasons)
        self.assertEqual(b.city, 'White House, TN')
        notify.assert_called_once()


@mock.patch('website.views.get_metal_prices', new=lambda: [])
@mock.patch('website.views.rate_limit_ok', new=lambda *a, **k: True)
@mock.patch('website.views.notify_spam_flag')
@mock.patch('website.views.notify_lead')
@mock.patch('website.views.verify_turnstile', return_value=True)
@mock.patch('website.views._post_to_fc')
class LeadFormAndTrackingTests(TestCase):
    LEAD = {'first_name': 'Pat', 'last_name': '.', 'email': 'pat@example.com', 'phone': '6155550100',
            'description': 'Old couch in the garage'}

    def test_every_service_page_form_is_accepted_as_sent(self, *_):
        """Six pages sent a service name /quote/ rejected, so the lead was not captured."""
        import html
        import re
        from website.forms import SERVICE_CHOICES
        from website.views import SERVICES
        checked = 0
        for slug, svc in SERVICES.items():
            if svc.get('custom_template'):
                continue
            page = self.client.get(f'/{slug}/').content.decode()
            value = html.unescape(re.search(r'name="service_type" value="([^"]*)"', page)[1])
            with self.subTest(slug=slug):
                self.assertIn(value, dict(SERVICE_CHOICES))
                r = self.client.post('/quote/', {**self.LEAD, 'service_type': value})
                self.assertRedirects(r, '/quote/success/', fetch_redirect_response=False)
            checked += 1
        self.assertEqual(BookingRequest.objects.filter(is_spam=False).count(), checked)

    def test_unknown_service_is_kept_as_other(self, *_):
        self.client.post('/quote/', {**self.LEAD, 'service_type': 'Something Old'})
        self.assertTrue(BookingRequest.objects.get().service_requested.startswith('Other'))

    def test_quote_lead_is_counted_once_without_personal_details(self, *_):
        r = self.client.post('/quote/', {**self.LEAD, 'service_type': 'Junk Removal'}, follow=True,
                             HTTP_REFERER='https://www.junkbustershauling.com/junk-removal/')
        page = r.content.decode()
        self.assertIn("'generate_lead'", page)
        self.assertIn('"lead_page": "/junk-removal/"', page)
        self.assertNotIn('pat@example.com', page)
        self.assertNotIn("'generate_lead'", self.client.get('/quote/success/').content.decode())

    def test_spam_is_not_counted(self, *_):
        r = self.client.post('/quote/', {**self.LEAD, 'service_type': 'Junk Removal', 'website_url': 'x'}, follow=True)
        self.assertNotIn("'generate_lead'", r.content.decode())
        self.assertTrue(BookingRequest.objects.get().is_spam)

    def test_booking_sends_omnihq_a_time_it_can_read(self, post_to_fc, *_):
        from datetime import datetime
        for label, hour in [('Morning (6:30am–12pm)', 6), ('Afternoon (12pm–4:30pm)', 12), ('Anytime', 9), ('', 9)]:
            r = self.client.post('/book/', {
                **self.LEAD, 'last_name': 'Lee', 'service_type': 'Junk Removal', 'address': '1 Main St',
                'city': 'Portland', 'state': 'TN', 'zip_code': '37148',
                'preferred_date': '2027-01-05', 'preferred_time': label}, follow=True)
            self.assertIn("'generate_lead'", r.content.decode())
            sent = [c.args[1] for c in post_to_fc.call_args_list if c.args[0] == 'schedule'][-1]
            self.assertEqual(datetime.fromisoformat(sent['preferred_datetime']).hour, hour)


class ServicePhotoTests(TestCase):
    def test_every_referenced_photo_exists(self):
        """demolition.png was referenced for months but only demolition.jpg exists."""
        import re
        from pathlib import Path
        from django.conf import settings
        base = Path(settings.BASE_DIR)
        sources = [base / 'website/views.py', *(base / 'website/templates/website').glob('*.html')]
        text = ''.join(f.read_text(encoding='utf-8') for f in sources)
        names = set(re.findall(r"img/([^'\"%]+\.(?:jpe?g|png))", text))
        self.assertGreater(len(names), 20)
        self.assertEqual([n for n in sorted(names) if not (base / 'static/img' / n).exists()], [])

    def test_job_photos_render_and_carry_no_location_data(self):
        """Phone photos embed the customer's GPS position; it must never ship."""
        from pathlib import Path
        from django.conf import settings
        from PIL import Image
        from website.views import JOB_PHOTOS, SERVICE_JOBS
        for job in JOB_PHOTOS.values():
            for img, _label, _alt in job['shots']:
                with Image.open(Path(settings.BASE_DIR) / 'static' / img) as im:
                    self.assertEqual(im.size, (900, job['height']), img)
                    self.assertEqual(len(im.getexif()), 0, img)
        with mock.patch('website.views._post_to_fc'), \
                mock.patch('website.google_reviews.get_reviews', return_value=([], False)):
            for path, keys in [(f'/{s}/', k) for s, k in SERVICE_JOBS.items()] + [('/gallery/', JOB_PHOTOS)]:
                html = self.client.get(path).content.decode()
                shots = sum(len(JOB_PHOTOS[k]['shots']) for k in keys)
                self.assertEqual(html.count('/img/jobs/') , shots, path)


class PageCopyTests(TestCase):
    """Text written for search engines or for us must never be shown to customers."""

    FILLER = [
        'seo', 'google keywords', 'keywords', 'hardcoded', 'update as needed', 'lorem ipsum',
        'service hubs', 'hub page', 'linked city page', 'green triangle', 'symphony',
        'airbnb', 'short-term rental', 'law enforcement', '24/7', 'open 24', 'passed through at cost',
    ]

    @mock.patch('urllib.request.urlopen', side_effect=OSError('offline in tests'))
    def test_no_filler_text_on_public_pages(self, _urlopen):
        import re
        from website.views import CITY_PAGES, SERVICES
        paths = ['/', '/services/', '/pricing/', '/faq/', '/areas-we-serve/', '/quote/', '/book/', '/contact/', '/gallery/']
        paths += [f'/{slug}/' for slug in SERVICES]
        paths += [f"/{city['slug']}/" for city in CITY_PAGES.values()]
        titles = {}
        for path in paths:
            resp = self.client.get(path)
            self.assertEqual(resp.status_code, 200, path)
            html = resp.content.decode()
            title = re.search(r'<title>(.*?)</title>', html, re.S).group(1).strip()
            self.assertNotIn(title, titles, f'{path} shares a title with {titles.get(title)}')
            titles[title] = path
            text = re.sub(r'<(script|style)\b.*?</\1>|<!--.*?-->', ' ', html, flags=re.S)
            text = re.sub(r'<[^>]+>', ' ', text).lower()
            for phrase in self.FILLER:
                with self.subTest(path=path, phrase=phrase):
                    self.assertIsNone(re.search(rf'\b{re.escape(phrase)}\b', text))
            for block in re.findall(r'<script type="application/ld\+json">(.*?)</script>', html, re.S):
                json.loads(block)

    def test_removed_short_term_rental_page_redirects(self):
        for slug in ('short-term-rental-turnover', 'air-bnb-cleaning', 'airbnb-cleaning'):
            resp = self.client.get(f'/{slug}/')
            self.assertRedirects(resp, '/services/', status_code=301, fetch_redirect_response=False)


class BlogPriceTests(TestCase):
    def test_waste_crisis_post_matches_pricing_and_keeps_a_backup(self):
        from website.models import BlogPost
        post = BlogPost.objects.get(slug='nashville-waste-crisis-junk-removal-costs')
        self.assertNotIn('at cost', post.body)
        self.assertNotIn('$10–$20', post.body)
        self.assertIn('$50 each when added to a load', post.body)
        backup = BlogPost.objects.get(slug='backup-nashville-waste-crisis-original')
        self.assertFalse(backup.is_live)
        self.assertIn('passed through at cost', backup.body)
        self.assertEqual(self.client.get(f'/blog/{backup.slug}/').status_code, 404)


class MetalPriceTests(TestCase):
    LIVE = {'HG': 5.41, 'XAG': 40.47, 'XAU': 3523.63}

    def setUp(self):
        from website import metal_prices
        for store in (metal_prices._prices, metal_prices._tried):
            store.clear()
            self.addCleanup(store.clear)

    def answer(self, url):
        import json
        return json.dumps({'price': self.LIVE[url.rsplit('/', 1)[1]]})

    def test_page_shows_fetched_prices(self):
        with mock.patch('website.metal_prices._get', side_effect=self.answer):
            page = self.client.get('/scrap-metal-pickup/').content.decode()
            data = self.client.get('/api/metal-prices/').json()['prices']
        self.assertEqual([m['price'] for m in data], [5.41, 40.47, 3523.63])
        self.assertIn('$5.41', page)
        self.assertIn('embed-widget-ticker-tape.js', page)
        self.assertNotIn('{#', page)
        self.assertNotIn('data-metal-price="aluminum"', page)
        self.assertNotIn('<option value="aluminum"', page)
        self.assertIn('data-price="3523.63"', page)

    def test_no_prices_are_shown_when_the_source_is_down_or_wrong(self):
        for effect in (OSError('down'), lambda url: '{"price": 0}'):
            self.setUp()
            with mock.patch('website.metal_prices._get', side_effect=effect), self.assertLogs('website.metal_prices', 'ERROR'):
                r = self.client.get('/scrap-metal-pickup/')
            self.assertEqual(r.status_code, 200)
            self.assertNotContains(r, 'data-metal-price')
            self.assertNotContains(r, 'Metal Value Calculator')


class ScrapMetalIsRemovalTests(TestCase):
    @mock.patch('urllib.request.urlopen', side_effect=OSError('offline in tests'))
    def test_no_page_offers_to_buy_scrap(self, _urlopen):
        import re
        from website.views import CITY_PAGES, SERVICES
        paths = ['/', '/services/', '/faq/', '/gallery/', '/pricing/', '/areas-we-serve/', '/llms.txt']
        paths += [f'/{s}/' for s in SERVICES] + [f"/{c['slug']}/" for c in CITY_PAGES.values()]
        for path in paths:
            page = re.sub(r'<[^>]+>', '', self.client.get(path).content.decode())
            found = re.search(r'we buy|(?<!not )buy scrap (?!metal\?)|metal buying|pickup (&amp;|&) buying|cash (paid )?on the spot|melt value|weigh(ing)? on-site|also buy|split(ting)? (of )?(the |what the )?scrap|negotiat\w+ a split|certified (scrap yard )?ticket|your share|money back|open to negotiating', page, re.I)
            self.assertIsNone(found, f'{path}: {found and found[0]}')


class PagesDoNotCompeteTests(TestCase):
    @mock.patch('urllib.request.urlopen', side_effect=OSError('offline in tests'))
    def test_no_two_pages_share_a_headline(self, _urlopen):
        """The homepage and /junk-removal/ had the same h1, so Google only ranked one."""
        import re
        from website.views import CITY_PAGES, SERVICES
        seen = {}
        for path in ['/'] + [f'/{s}/' for s in SERVICES] + [f"/{c['slug']}/" for c in CITY_PAGES.values()]:
            h1 = re.search(r'<h1[^>]*>(.*?)</h1>', self.client.get(path).content.decode(), re.S)[1].strip()
            self.assertNotIn(h1, seen, f'{path} has the same headline as {seen.get(h1)}')
            seen[h1] = path


class PageDepthTests(TestCase):
    """Service and city pages need real content, and city pages must not be copies of each other."""

    @mock.patch('urllib.request.urlopen', side_effect=OSError('offline in tests'))
    def test_pages_have_real_and_distinct_content(self, _urlopen):
        import re
        from website.page_content import CITY_CONTENT, SERVICE_CONTENT
        from website.views import CITY_PAGES, SERVICES
        custom = {slug for slug, s in SERVICES.items() if s.get('custom_template')}
        self.assertEqual(set(SERVICE_CONTENT), set(SERVICES) - custom)
        self.assertEqual(set(CITY_CONTENT), set(CITY_PAGES))
        slugs = list(SERVICE_CONTENT) + [CITY_PAGES[k]['slug'] for k in CITY_CONTENT]
        seen = {}
        for slug in slugs:
            html = self.client.get(f'/{slug}/').content.decode()
            start = html.index('class="service-hero')
            text = re.sub(r'<(script|style)\b.*?</\1>', ' ', html[start:html.index('location-grid')], flags=re.S)
            with self.subTest(slug=slug):
                self.assertGreater(len(re.sub(r'<[^>]+>', ' ', text).split()), 650)
            for heading in re.findall(r'<h2>(.*?)</h2>', text):
                self.assertNotIn(heading, seen, f'{slug} repeats a heading from {seen.get(heading)}')
                seen[heading] = slug
