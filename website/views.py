import logging
from django.shortcuts import render, redirect
from django.http import Http404, HttpResponse
from django.views.decorators.http import require_http_methods
from django.core.mail import EmailMessage, EmailMultiAlternatives
from django.conf import settings
from .metal_prices import get_metal_prices
from .page_content import CITY_CONTENT, SERVICE_CONTENT
from .forms import QuoteForm, BookingForm, TIME_WINDOW_START
from .models import BookingRequest, GiftCard
from .omnihq_client import ohq_headers
from .spam import is_spam, check_honeypot, rate_limit_ok, get_client_ip, notify_spam_flag, notify_lead, verify_turnstile

log = logging.getLogger(__name__)

def _utm_info(session):
    """Return (lead_source, referrer) strings from session UTM data."""
    parts = []
    for k in ['utm_source', 'utm_medium', 'utm_campaign', 'utm_term', 'utm_content']:
        v = session.get(k, '')
        if v:
            parts.append(f"{k}={v}")
    lead_source = session.get('utm_source', '') or 'Website'
    referrer = session.get('utm_referrer', '')
    if len(parts) > 1:
        lead_source = ' / '.join(parts)
    return lead_source, referrer


def _call_fc(endpoint, payload):
    """Call OmniHQ embed API and return parsed JSON dict. Returns None on failure."""
    try:
        import urllib.request as _ur, json as _j
        data = _j.dumps(payload).encode()
        req = _ur.Request(
            settings.OMNIHQ_EMBED_URL.format(endpoint=endpoint),
            data=data,
            headers=ohq_headers({
                'Content-Type': 'application/json',
                'X-FC-EMBED-KEY': settings.OMNIHQ_EMBED_API_KEY,
            })
        )
        with _ur.urlopen(req, timeout=3) as resp:
            return _j.loads(resp.read())
    except Exception:
        log.exception('call to OmniHQ failed: endpoint=%s', endpoint)
        return None


def _post_to_fc(endpoint, payload):
    """Forward data to OmniHQ embed API. Fail silently if OmniHQ is down."""
    try:
        import urllib.request as _ur, json as _j
        data = _j.dumps(payload).encode()
        req = _ur.Request(
            settings.OMNIHQ_EMBED_URL.format(endpoint=endpoint),
            data=data,
            headers=ohq_headers({
                'Content-Type': 'application/json',
                'X-FC-EMBED-KEY': settings.OMNIHQ_EMBED_API_KEY,
            })
        )
        _ur.urlopen(req, timeout=3)
    except Exception:
        # A lead that doesn't reach OmniHQ must be visible (Sentry), not silent.
        log.exception('forward to OmniHQ failed: endpoint=%s', endpoint)


import json as _json
import uuid as _uuid
from django.views.decorators.csrf import csrf_exempt
from django.http import JsonResponse

_OHQ_KEY  = settings.OMNIHQ_EMBED_API_KEY


def _call_fc_multipart(endpoint, fields, files=None):
    """POST multipart/form-data to OmniHQ embed API. Returns parsed JSON or None."""
    boundary = _uuid.uuid4().hex
    parts = []
    for name, value in fields.items():
        parts.append(
            f'--{boundary}\r\nContent-Disposition: form-data; name="{name}"\r\n\r\n{value}\r\n'.encode()
        )
    if files:
        for field_name, (filename, filedata, ctype) in files.items():
            parts.append(
                f'--{boundary}\r\nContent-Disposition: form-data; name="{field_name}"; filename="{filename}"\r\nContent-Type: {ctype}\r\n\r\n'.encode()
                + filedata + b'\r\n'
            )
    parts.append(f'--{boundary}--\r\n'.encode())
    body = b''.join(parts)
    try:
        import urllib.request as _ur
        req = _ur.Request(
            settings.OMNIHQ_EMBED_URL.format(endpoint=endpoint),
            data=body,
            headers=ohq_headers({
                'Content-Type': f'multipart/form-data; boundary={boundary}',
                'X-FC-EMBED-KEY': _OHQ_KEY,
            }),
        )
        with _ur.urlopen(req, timeout=5) as resp:
            return _json.loads(resp.read())
    except Exception:
        log.exception('multipart call to OmniHQ failed: endpoint=%s', endpoint)
        return None


def metal_prices(request):
    """Current prices, polled by the tracker on the scrap metal page."""
    resp = JsonResponse({'prices': get_metal_prices()})
    resp['Cache-Control'] = 'no-store'
    return resp


@require_http_methods(["POST"])
def availability_proxy(request):
    """Server-side proxy for FC availability — keeps the embed API key off the client."""
    try:
        payload = _json.loads(request.body)
        month = str(payload.get('month', ''))[:7]
    except Exception:
        return JsonResponse({'success': False, 'busy_dates': []}, status=400)
    result = _call_fc('availability', {'month': month})
    if result:
        return JsonResponse(result)
    return JsonResponse({'success': False, 'busy_dates': []})


@csrf_exempt
@require_http_methods(["POST"])
def chat_proxy(request):
    """Relay chat widget messages to OmniHQ and send email notification."""
    content_type = request.content_type or ''
    attachment_file = None

    if 'multipart' in content_type:
        name      = request.POST.get('name', '').strip() or 'Website visitor'
        phone     = request.POST.get('phone', '').strip()
        email_val = request.POST.get('email', '').strip()
        message   = request.POST.get('message', '').strip()
        thread_id = request.POST.get('thread_id', '').strip()
        attachment_file = request.FILES.get('attachment')
    else:
        try:
            payload = _json.loads(request.body)
        except Exception:
            return JsonResponse({'success': False, 'message': 'Invalid request.'}, status=400)
        name      = payload.get('name', '').strip() or 'Website visitor'
        phone     = payload.get('phone', '').strip()
        email_val = payload.get('email', '').strip()
        message   = payload.get('message', '').strip()
        thread_id = payload.get('thread_id', '').strip()

    if not message:
        return JsonResponse({'success': False, 'message': 'Message is required.'}, status=400)

    # Rate limit only on new conversations — existing threads stay frictionless
    if not thread_id and not rate_limit_ok(request, 'chat', limit=5, window=3600):
        return JsonResponse({'success': True, 'thread_id': ''})

    # Turnstile only on first message; continuing an existing conversation stays frictionless
    if not thread_id and not verify_turnstile(request):
        return JsonResponse({'success': False, 'message': 'Verification failed. Please refresh and try again.'}, status=400)

    # Spam scoring on the first message only. Flagged → save marker row, return
    # generic success so bots cannot probe the filter, do NOT forward to OmniHQ.
    if not thread_id:
        flagged, reasons = is_spam(name=name, phone=phone, email=email_val, message=message)
        if flagged:
            booking = None
            try:
                parts = name.split(' ', 1)
                booking = BookingRequest.objects.create(
                    first_name=parts[0] or 'Chat',
                    last_name=parts[1] if len(parts) > 1 else '.',
                    email=email_val or 'noemail@provided.com',
                    phone=phone or '',
                    service_requested='CHAT (spam)',
                    notes=message,
                    ip_address=get_client_ip(request),
                    is_spam=True,
                    spam_reasons=','.join(reasons),
                )
            except Exception:
                log.exception('chat: failed to save flagged BookingRequest')
            if booking:
                notify_spam_flag(booking)
            return JsonResponse({'success': True, 'thread_id': ''})

    lead_source, referrer = _utm_info(request.session)
    fields = {'name': name, 'phone': phone, 'email': email_val, 'message': message,
              'lead_source': lead_source, 'referrer': referrer}
    if thread_id:
        fields['thread_id'] = thread_id

    if attachment_file:
        fc_result = _call_fc_multipart('chat', fields, {
            'attachment': (attachment_file.name, attachment_file.read(), attachment_file.content_type or 'application/octet-stream')
        })
    else:
        fc_result = _call_fc('chat', fields)

    returned_thread_id = (fc_result or {}).get('thread_id') or thread_id or ''

    # Send email + Telegram alert only on first message (no existing thread_id)
    if not thread_id:
        chat_booking = None
        try:
            parts = name.split(' ', 1)
            chat_booking = BookingRequest.objects.create(
                first_name=parts[0] or 'Chat',
                last_name=parts[1] if len(parts) > 1 else '.',
                email=email_val or 'noemail@provided.com',
                phone=phone or '',
                service_requested='CHAT',
                notes=message,
                ip_address=get_client_ip(request),
                is_spam=False,
                spam_reasons='',
            )
        except Exception:
            log.exception('chat: failed to save BookingRequest')

        if chat_booking:
            notify_lead(chat_booking)

        try:
            body_text = (
                f"New chat message from {name}\n\n"
                f"Phone: {phone or 'Not provided'}\n"
                f"Email: {email_val or 'Not provided'}\n\n"
                f"Message:\n{message}"
            )
            EmailMessage(
                subject=f"[JunkBusters Chat] Message from {name}",
                body=body_text,
                from_email=settings.DEFAULT_FROM_EMAIL,
                to=[settings.CONTACT_EMAIL],
                reply_to=[email_val] if email_val else [],
            ).send(fail_silently=False)
        except Exception:
            log.exception('chat: email notify failed')

    return JsonResponse({'success': True, 'thread_id': str(returned_thread_id)})


@require_http_methods(["GET"])
def chat_poll(request):
    """Proxy poll requests to OmniHQ for new outbound messages."""
    import urllib.request as _ur, urllib.parse as _up
    thread_id = request.GET.get('thread_id', '')
    since     = request.GET.get('since', '')
    if not thread_id:
        return JsonResponse({'messages': []})
    try:
        params = _up.urlencode({'thread_id': thread_id, 'since': since, 'key': _OHQ_KEY})
        url = settings.OMNIHQ_EMBED_URL.format(endpoint='chat/poll') + '?' + params
        req = _ur.Request(url, headers=ohq_headers())
        with _ur.urlopen(req, timeout=4) as resp:
            return JsonResponse(_json.loads(resp.read()))
    except Exception:
        log.warning('chat poll to OmniHQ failed', exc_info=True)
        return JsonResponse({'messages': []})


# ── Shared data ───────────────────────────────────────────────────────────────

REVIEWS = [
    {'stars': 5, 'text': "They were great! Moved everything out quickly and would absolutely use them again! I had to add to my review...I called them a couple of days ago for the 2nd time and they came this morning! They are great to work with so nice and kind! I know who I will be calling next time!", 'author': 'Jennifer B.'},
    {'stars': 5, 'text': "I am so glad we hired Junk Busters to come help us and clean up our yard. Christian was very responsive, professional, and scheduled to come take care of it in 24 hours. He seriously did such a great job in the awful heat of July. I cannot recommend him enough!", 'author': 'Shelby H.'},
    {'stars': 5, 'text': "Christian and his team at Junk Busters were quick, professional, and so nice! I gave out their info to two other friends who plan to book them as well! Absolutely would recommend them to anyone who needs to get rid of old junk, big or small.", 'author': 'Claire W.'},
    {'stars': 5, 'text': "Needed a shed cleaned out and Christian and his wife did an amazing job! They were very thorough and got the job done quickly and painlessly! Would definitely use them again if needed!", 'author': 'Leslie D.'},
]

CITY_URL_MAP = {
    # Every town name still resolves to a URL. Towns whose own city page was
    # removed in the 2026-08-17 consolidation now point to the nearest surviving
    # hub: Kentucky towns -> franklin-ky, everything else -> nashville. The
    # names themselves stay so /areas-we-serve/ and service-page "we also serve"
    # lists still show them as content.
    'Nashville, TN': '/junk-removal-nashville/',
    'East Nashville, TN': '/junk-removal-nashville/',
    'Antioch, TN': '/junk-removal-nashville/',
    'Donelson, TN': '/junk-removal-nashville/',
    'Bellevue, TN': '/junk-removal-nashville/',
    'Hermitage, TN': '/junk-removal-nashville/',
    'Madison, TN': '/junk-removal-nashville/',
    'Berry Hill, TN': '/junk-removal-nashville/',
    'Old Hickory, TN': '/junk-removal-nashville/',
    'Clarksville, TN': '/junk-removal-nashville/',
    'Fort Campbell, KY': '/junk-removal-nashville/',
    'Oak Grove, KY': '/junk-removal-nashville/',
    'Hopkinsville, KY': '/junk-removal-nashville/',
    'Cunningham, TN': '/junk-removal-nashville/',
    'Bowling Green, KY': '/junk-removal-franklin-ky/',
    'Alvaton, KY': '/junk-removal-franklin-ky/',
    'Smiths Grove, KY': '/junk-removal-franklin-ky/',
    'White House, TN': '/junk-removal-white-house-tn/',
    'Greenbrier, TN': '/junk-removal-white-house-tn/',
    'Millersville, TN': '/junk-removal-white-house-tn/',
    'Cottontown, TN': '/junk-removal-white-house-tn/',
    'Cedar Hill, TN': '/junk-removal-white-house-tn/',
    'Hendersonville, TN': '/junk-removal-hendersonville-tn/',
    'Gallatin, TN': '/junk-removal-gallatin-tn/',
    'Westmoreland, TN': '/junk-removal-gallatin-tn/',
    'Bethpage, TN': '/junk-removal-gallatin-tn/',
    'Portland, TN': '/junk-removal-portland-tn/',
    'Mitchellville, TN': '/junk-removal-portland-tn/',
    'Springfield, TN': '/junk-removal-springfield-tn/',
    'Coopertown, TN': '/junk-removal-springfield-tn/',
    'Adams, TN': '/junk-removal-springfield-tn/',
    'Franklin, TN': '/junk-removal-nashville/',
    'Brentwood, TN': '/junk-removal-nashville/',
    'Spring Hill, TN': '/junk-removal-nashville/',
    'Nolensville, TN': '/junk-removal-nashville/',
    'Thompson\'s Station, TN': '/junk-removal-nashville/',
    'Fairview, TN': '/junk-removal-nashville/',
    'College Grove, TN': '/junk-removal-nashville/',
    'Goodlettsville, TN': '/junk-removal-goodlettsville-tn/',
    'Ridgetop, TN': '/junk-removal-goodlettsville-tn/',
    'Murfreesboro, TN': '/junk-removal-nashville/',
    'Smyrna, TN': '/junk-removal-nashville/',
    'La Vergne, TN': '/junk-removal-nashville/',
    'Lavergne, TN': '/junk-removal-nashville/',
    'Lebanon, TN': '/junk-removal-nashville/',
    'Mt. Juliet, TN': '/junk-removal-nashville/',
    'Watertown, TN': '/junk-removal-nashville/',
    'Carthage, TN': '/junk-removal-nashville/',
    'Gladeville, TN': '/junk-removal-nashville/',
    'Eagleville, TN': '/junk-removal-nashville/',
    'Ashland City, TN': '/junk-removal-nashville/',
    'Kingston Springs, TN': '/junk-removal-nashville/',
    'Pegram, TN': '/junk-removal-nashville/',
    'Pleasant View, TN': '/junk-removal-nashville/',
    'Chapmansboro, TN': '/junk-removal-nashville/',
    'Pembroke, TN': '/junk-removal-nashville/',
    'Southside, TN': '/junk-removal-nashville/',
    'Orlinda, TN': '/junk-removal-springfield-tn/',
    'Russellville, KY': '/junk-removal-franklin-ky/',
    'Scottsville, KY': '/junk-removal-franklin-ky/',
    'Adairville, KY': '/junk-removal-franklin-ky/',
    'Franklin, KY': '/junk-removal-franklin-ky/',
    'Auburn, KY': '/junk-removal-franklin-ky/',
    'Lewisburg, KY': '/junk-removal-franklin-ky/',
    'Oakland, KY': '/junk-removal-franklin-ky/',
    'Woodburn, KY': '/junk-removal-franklin-ky/',
    'Rockfield, KY': '/junk-removal-franklin-ky/',
    'Morgantown, KY': '/junk-removal-franklin-ky/',
    # Counties resolve to their nearest hub so county chips on service pages
    # link to a city hub rather than falling back to /areas-we-serve/.
    'Davidson County, TN':   '/junk-removal-nashville/',
    'Robertson County, TN':  '/junk-removal-springfield-tn/',
    'Sumner County, TN':     '/junk-removal-gallatin-tn/',
    'Williamson County, TN': '/junk-removal-nashville/',
    'Wilson County, TN':     '/junk-removal-nashville/',
    'Rutherford County, TN': '/junk-removal-nashville/',
    'Cheatham County, TN':   '/junk-removal-nashville/',
    'Montgomery County, TN': '/junk-removal-nashville/',
    'Warren County, KY':     '/junk-removal-franklin-ky/',
    'Logan County, KY':      '/junk-removal-franklin-ky/',
    'Simpson County, KY':    '/junk-removal-franklin-ky/',
    'Allen County, KY':      '/junk-removal-franklin-ky/',
}


def enrich_areas(areas):
    """Convert a list of area name strings to dicts with name + url."""
    return [{'name': a, 'url': CITY_URL_MAP.get(a, '/areas-we-serve/')} for a in areas]


# Cities rendered as clickable links on /areas-we-serve/. Only the 8 surviving
# city pages appear here. The other 15 towns still appear on that page as
# plain-text chips (see areas() view's tn_areas / ky_areas), so no service-area
# names disappear from the page — only the links do.
SERVICE_AREAS_PRIMARY = [
    # Tennessee
    {'name': 'Nashville, TN',      'url': '/junk-removal-nashville/'},
    {'name': 'Goodlettsville, TN', 'url': '/junk-removal-goodlettsville-tn/'},
    {'name': 'Springfield, TN',    'url': '/junk-removal-springfield-tn/'},
    {'name': 'White House, TN',    'url': '/junk-removal-white-house-tn/'},
    {'name': 'Gallatin, TN',       'url': '/junk-removal-gallatin-tn/'},
    {'name': 'Hendersonville, TN', 'url': '/junk-removal-hendersonville-tn/'},
    {'name': 'Portland, TN',       'url': '/junk-removal-portland-tn/'},
    # Kentucky
    {'name': 'Franklin, KY',       'url': '/junk-removal-franklin-ky/'},
]
# Counties still show as clickable links, but retargeted to the nearest surviving
# hub. Williamson, Wilson, Rutherford, Cheatham, Montgomery all serve from
# Nashville; Warren, Logan, Allen KY all serve from Franklin KY.
SERVICE_AREAS_SECONDARY = [
    # Tennessee counties
    {'name': 'Davidson County, TN',   'url': '/junk-removal-nashville/'},
    {'name': 'Robertson County, TN',  'url': '/junk-removal-springfield-tn/'},
    {'name': 'Sumner County, TN',     'url': '/junk-removal-gallatin-tn/'},
    {'name': 'Williamson County, TN', 'url': '/junk-removal-nashville/'},
    {'name': 'Wilson County, TN',     'url': '/junk-removal-nashville/'},
    {'name': 'Rutherford County, TN', 'url': '/junk-removal-nashville/'},
    {'name': 'Cheatham County, TN',   'url': '/junk-removal-nashville/'},
    {'name': 'Montgomery County, TN', 'url': '/junk-removal-nashville/'},
    # Kentucky counties
    {'name': 'Warren County, KY',     'url': '/junk-removal-franklin-ky/'},
    {'name': 'Logan County, KY',      'url': '/junk-removal-franklin-ky/'},
    {'name': 'Simpson County, KY',    'url': '/junk-removal-franklin-ky/'},
    {'name': 'Allen County, KY',      'url': '/junk-removal-franklin-ky/'},
]

NASHVILLE_AREAS = [
    'Hendersonville', 'Springfield', 'Gallatin', 'Franklin TN',
    'White House', 'Smyrna', 'Lebanon', 'Clarksville',
    'Goodlettsville', 'Spring Hill', 'Portland', 'La Vergne',
]

# ── Legacy 301 redirects (old slugs Google still has indexed) ─────────────────

LEGACY_REDIRECTS = {
    # Renamed service slugs
    'bulk-cardboard-removal-and-pickup': '/bulk-cardboard-removal/',

    # Old junk-removal-service-{city}-{state} city pages. Historically pointed
    # at the corresponding hub city; in the 2026-08-17 consolidation those hubs
    # were reduced to 8 survivors, so every old-service-city URL now goes
    # directly to the nearest surviving hub in a single 301 hop (Kentucky ->
    # franklin-ky, everything else -> nashville).
    'junk-removal-service-clarksville-tn':      '/junk-removal-nashville/',
    'junk-removal-service-nashville-tn':         '/junk-removal-nashville/',
    'junk-removal-service-bowling-green-ky':     '/junk-removal-franklin-ky/',
    'junk-removal-service-gallatin-tn':          '/junk-removal-gallatin-tn/',
    'junk-removal-service-hendersonville-tn':    '/junk-removal-hendersonville-tn/',
    'junk-removal-service-white-house-tn':       '/junk-removal-white-house-tn/',
    'junk-removal-service-springfield-tn':       '/junk-removal-springfield-tn/',
    'junk-removal-service-franklin-tn':          '/junk-removal-nashville/',
    'junk-removal-service-goodlettsville-tn':    '/junk-removal-goodlettsville-tn/',
    'junk-removal-service-portland-tn':          '/junk-removal-portland-tn/',
    'junk-removal-service-scottsville-ky':       '/junk-removal-franklin-ky/',
    'junk-removal-service-adairville-ky':        '/junk-removal-franklin-ky/',
    'junk-removal-service-russellville-ky':      '/junk-removal-franklin-ky/',
    'junk-removal-service-franklin-ky':          '/junk-removal-franklin-ky/',
    'junk-removal-service-auburn-ky':            '/junk-removal-franklin-ky/',
    'junk-removal-service-lewisburg-ky':         '/junk-removal-franklin-ky/',
    'junk-removal-service-davidson-county-tn':   '/junk-removal-nashville/',
    'junk-removal-service-sumner-county-tn':     '/junk-removal-hendersonville-tn/',
    'junk-removal-service-robertson-county-tn':  '/junk-removal-springfield-tn/',
    'junk-removal-service-montgomery-county-tn': '/junk-removal-nashville/',
    'junk-removal-service-warren-county-ky':     '/junk-removal-franklin-ky/',
    'junk-removal-service-middle-tn':            '/junk-removal-nashville/',
    'junk-removal-service-southern-ky':          '/junk-removal-franklin-ky/',

    # Service page renames (from the S12 rewire out of urls.py _R() lists)
    'shed-demolition':                  '/light-demolition/',
    'airbnb-cleaning':                  '/services/',
    'air-bnb':                          '/services/',
    'short-term-rental':                '/services/',
    'move-in-out-cleaning':             '/move-in-move-out-cleaning/',
    'move-in-move-out':                 '/move-in-move-out-cleaning/',
    'moving-cleaning':                  '/move-in-move-out-cleaning/',
    'scrap-metal':                      '/scrap-metal-pickup/',
    'hoarder-cleanout':                 '/estate-hoarder-cleanout/',
    'estate-cleanout':                  '/estate-clean-out/',
    'eviction-cleanout':                '/eviction-clean-out/',
    'foreclosure-cleanout':             '/foreclosure-clean-out/',
    'garage-cleanout':                  '/garage-clean-out/',
    'storage-unit':                     '/storage-unit-clean-out/',
    'storage-cleanout':                 '/storage-unit-clean-out/',
    'hot-tub':                          '/hot-tub-removal/',
    'hot-tub-removal-service':          '/hot-tub-removal/',
    'property-manager':                 '/property-manager-hub/',
    'bulk-cardboard':                   '/bulk-cardboard-removal/',
    'fence':                            '/fence-removal/',
    'junk-removal-services':            '/junk-removal/',
    'residential-junk-removal':         '/junk-removal/',
    'light-demo':                       '/light-demolition/',
    'demolition':                       '/light-demolition/',
    # Air-duct-cleaning removed as an orphan service (2026-08-17). Redirect to
    # the services index.
    'air-duct-cleaning':                '/services/',

    # Services discontinued 2026-12-29 (regular/maid cleaning and trailer
    # rental) plus the duplicate move-out page. Redirect to the closest service
    # still offered.
    'residential-cleaning':             '/services/',
    'recurring-maid-services':          '/services/',
    'short-term-rental-turnover':       '/services/',
    'air-bnb-cleaning':                 '/services/',
    'move-out-deep-cleaning':           '/move-in-move-out-cleaning/',
    'dump-trailer-rental':              '/junk-removal/',
    'dump-trailer':                     '/junk-removal/',

    # City slug no-suffix / wrong-suffix variants. Every one goes to a surviving
    # hub in a single 301 hop; historically some 301'd to a removed city page
    # which then would have needed a second 301. Consolidated.
    'junk-removal-nashville-tn':        '/junk-removal-nashville/',
    'junk-removal-clarksville-tn':      '/junk-removal-nashville/',
    'junk-removal-bowling-green-ky':    '/junk-removal-franklin-ky/',
    'junk-removal-white-house':         '/junk-removal-white-house-tn/',
    'junk-removal-hendersonville':      '/junk-removal-hendersonville-tn/',
    'junk-removal-gallatin':            '/junk-removal-gallatin-tn/',
    'junk-removal-springfield':         '/junk-removal-springfield-tn/',
    'junk-removal-franklin':            '/junk-removal-nashville/',
    'junk-removal-goodlettsville':      '/junk-removal-goodlettsville-tn/',
    'junk-removal-portland':            '/junk-removal-portland-tn/',
    'junk-removal-murfreesboro':        '/junk-removal-nashville/',
    'junk-removal-smyrna':              '/junk-removal-nashville/',
    'junk-removal-lavergne':            '/junk-removal-nashville/',
    'junk-removal-lebanon':             '/junk-removal-nashville/',
    'junk-removal-russellville':        '/junk-removal-franklin-ky/',
    'junk-removal-franklin-ky-tn':      '/junk-removal-franklin-ky/',
    'junk-removal-scottsville':         '/junk-removal-franklin-ky/',
    'junk-removal-brentwood':           '/junk-removal-nashville/',
    'junk-removal-spring-hill':         '/junk-removal-nashville/',
    'junk-removal-mt-juliet':           '/junk-removal-nashville/',
    'junk-removal-nolensville':         '/junk-removal-nashville/',
    'junk-removal-ashland-city':        '/junk-removal-nashville/',

    # 2026-08-17 city-page consolidation: 15 city pages removed. Each redirects
    # to the nearest surviving hub. KY pages must not redirect into TN pages.
    'junk-removal-clarksville':         '/junk-removal-nashville/',
    'junk-removal-bowling-green':       '/junk-removal-franklin-ky/',
    'junk-removal-russellville-ky':     '/junk-removal-franklin-ky/',
    'junk-removal-scottsville-ky':      '/junk-removal-franklin-ky/',
    'junk-removal-lebanon-tn':          '/junk-removal-nashville/',
    'junk-removal-ashland-city-tn':     '/junk-removal-nashville/',
    'junk-removal-mt-juliet-tn':        '/junk-removal-nashville/',
    'junk-removal-brentwood-tn':        '/junk-removal-nashville/',
    'junk-removal-franklin-tn':         '/junk-removal-nashville/',
    'junk-removal-spring-hill-tn':      '/junk-removal-nashville/',
    'junk-removal-murfreesboro-tn':     '/junk-removal-nashville/',
    'junk-removal-smyrna-tn':           '/junk-removal-nashville/',
    'junk-removal-lavergne-tn':         '/junk-removal-nashville/',
    'junk-removal-nolensville-tn':      '/junk-removal-nashville/',
    'kentucky':                         '/junk-removal-franklin-ky/',
}

# ── Service page data ─────────────────────────────────────────────────────────

# Real job photos, shown as before/after sets on service pages and the gallery.
# Each shot is (image, label, alt text). 'height' is for a 900px-wide image.
JOB_PHOTOS = {
    'bio-hall': {
        'title': 'Biohazard Cleanup: Floor Removal', 'height': 1200,
        'caption': 'Animal feces and urine had soaked through this home\'s floors. We removed the junk and tore out the damaged flooring.',
        'shots': [
            ('img/jobs/bio-floor-before.jpg', 'Before', 'Hardwood floor inside a front door soaked black with animal feces and urine'),
            ('img/jobs/bio-hall-during.jpg', 'During', 'Hallway with contaminated wood flooring torn up during a biohazard cleanup'),
            ('img/jobs/bio-subfloor-damage.jpg', 'Flooring Out', 'Stained subfloor by an entry door after urine-damaged flooring was removed'),
        ],
    },
    'bio-bathroom': {
        'title': 'Biohazard Cleanup: Bathroom', 'height': 919,
        'caption': 'Flooring pulled up, then the bathroom and subfloor deep cleaned and sanitized.',
        'shots': [
            ('img/jobs/bio-bathroom-during.jpg', 'Flooring Out', 'Bathroom with the flooring removed and a dark, stained subfloor'),
            ('img/jobs/bio-bathroom-after.jpg', 'Cleaned', 'The same bathroom subfloor after deep cleaning'),
        ],
    },
    'bio-floors': {
        'title': 'Biohazard Cleanup: Kitchen and Bedroom', 'height': 1200,
        'caption': 'Contaminated flooring hauled away and the rooms cleaned, ready for new floors.',
        'shots': [
            ('img/jobs/bio-kitchen-after.jpg', 'Kitchen', 'Kitchen and laundry area with damaged flooring removed'),
            ('img/jobs/bio-bedroom-after.jpg', 'Bedroom', 'Empty bedroom with damaged flooring removed down to the subfloor'),
        ],
    },
    'bio-rooms': {
        'title': 'Biohazard Cleanup: Back Bedrooms', 'height': 1200,
        'caption': 'The floors in the two back bedrooms could be saved, so we kept them and sanitized them.',
        'shots': [
            ('img/jobs/bio-room-1-after.jpg', 'After', 'Clean, empty room with wood-look flooring and a ceiling fan'),
            ('img/jobs/bio-room-2-after.jpg', 'After', 'Clean, empty bedroom with wood-look flooring'),
        ],
    },
    'kitchen': {
        'title': 'Eviction Cleanout: Kitchen Demolition', 'height': 1200,
        'caption': 'Belongings cleared first, then cabinets, countertops, and appliances torn out and hauled away.',
        'shots': [
            ('img/jobs/evict-kitchen-lived-in.jpg', 'Before', 'Kitchen full of dishes, boxes, and belongings before an eviction cleanout'),
            ('img/jobs/kitchen-demolition-before.jpg', 'Cleared out', 'Kitchen with blue cabinets, cooktop, and dishwasher before demolition'),
            ('img/jobs/kitchen-demolition-after.jpg', 'Demolition', 'Same kitchen with cabinets and countertops removed down to the walls'),
        ],
    },
    # Same house as 'kitchen' above. House number and personal photos are cropped out.
    'evict-yard': {
        'title': 'Eviction Cleanout: Front Yard', 'height': 900,
        'caption': 'A full house of furniture, mattresses, and belongings for us to haul off.',
        'shots': [
            ('img/jobs/evict-yard-front.jpg', 'Before', 'Furniture, mattresses, and boxes piled in a front yard during an eviction cleanout'),
            ('img/jobs/evict-yard-left.jpg', 'Before', 'Mattresses, shelving, and trash bags piled in a front yard'),
            ('img/jobs/evict-yard-side.jpg', 'Before', 'Large pile of furniture, bins, and trash bags on a lawn'),
        ],
    },
    'evict-back': {
        'title': 'Eviction Cleanout: Back Yard & Driveway', 'height': 900,
        'caption': 'Tools, storage bins, trash bags, and debris outside the home.',
        'shots': [
            ('img/jobs/evict-backyard.jpg', 'Back yard, before', 'Back yard filled with tools, storage bins, and debris'),
            ('img/jobs/evict-driveway.jpg', 'Driveway, before', 'Long pile of trash bags, boxes, and furniture beside a driveway'),
        ],
    },
    'evict-dining': {
        'title': 'Eviction Cleanout: Dining Room Demolition', 'height': 900,
        'caption': 'Built-in cabinets torn out and hauled away.',
        'shots': [
            ('img/jobs/evict-dining-before.jpg', 'Before', 'Dining room with blue and green built-in cabinets'),
            ('img/jobs/evict-dining-after.jpg', 'After', 'The same dining room wall with the built-in cabinets removed'),
        ],
    },
    'evict-bedrooms': {
        'title': 'Eviction Cleanout: Bedrooms', 'height': 1200,
        'caption': 'Bedrooms emptied out after the eviction.',
        'shots': [
            ('img/jobs/evict-bedroom-1.jpg', 'After', 'Empty bedroom with blue and green walls after an eviction cleanout'),
            ('img/jobs/evict-bedroom-2.jpg', 'After', 'Empty bedroom with dark blue walls after an eviction cleanout'),
        ],
    },
    'evict-more': {
        'title': 'Eviction Cleanout: Bathroom & Basement', 'height': 900,
        'caption': 'Cleared from the upstairs bathroom down to the basement.',
        'shots': [
            ('img/jobs/evict-bathroom.jpg', 'Bathroom, after', 'Bathroom cleared after an eviction cleanout'),
            ('img/jobs/evict-basement.jpg', 'Basement, after', 'Large basement cleared after an eviction cleanout'),
        ],
    },
    'hoarder-garage': {
        'title': 'Hoarder Garage Cleanout', 'height': 1200,
        'caption': 'Packed wall to wall, then cleared so the floor is usable again.',
        'shots': [
            ('img/jobs/hoarder-garage-before.jpg', 'Before', 'Garage floor buried in clothes, boxes, and decorations before a hoarder cleanout'),
            ('img/jobs/hoarder-garage-after.jpg', 'After', 'The same garage with the floor cleared after a hoarder cleanout'),
        ],
    },
    'gut-front': {
        'title': 'Full Interior Demolition', 'height': 1200,
        'caption': 'Walls, ceilings, and subfloor taken out, down to the framing.',
        'shots': [
            ('img/jobs/gut-front-during.jpg', 'During', 'House interior mid-demolition with walls open to the studs and debris on the floor'),
            ('img/jobs/gut-front-after.jpg', 'After', 'The same rooms with the subfloor removed and floor joists exposed'),
        ],
    },
    'gut-back': {
        'title': 'Full Interior Demolition: Opposite View', 'height': 1200,
        'caption': 'Old subfloor pulled up and the debris hauled away.',
        'shots': [
            ('img/jobs/gut-back-during-1.jpg', 'During', 'Exposed studs, ceiling framing, and floor joists during a full interior demolition'),
            ('img/jobs/gut-back-during-2.jpg', 'During', 'Demolition tools and debris in a house stripped to the framing'),
            ('img/jobs/gut-back-after.jpg', 'After', 'The same rooms with the subfloor removed and debris cleared'),
        ],
    },
    'condo-bath': {
        'title': 'Two-Story Condo: Bathroom Demolition', 'height': 1200,
        'caption': 'Toilets, flooring, and subfloor removed, with the plumbing lines left in place.',
        'shots': [
            ('img/jobs/condo-bath-1.jpg', 'Tub bathroom', 'Condo bathroom with the subfloor removed and plumbing exposed beside the tub'),
            ('img/jobs/condo-bath-2.jpg', 'Second bathroom', 'Condo bathroom with the toilet and subfloor removed'),
            ('img/jobs/condo-bath-3.jpg', 'Doorway view', 'Doorway into a condo bathroom with the subfloor removed'),
        ],
    },
    'condo-bedrooms': {
        'title': 'Two-Story Condo: Bedroom Subfloors', 'height': 900,
        'caption': 'Second-story subfloor taken up to the floor trusses.',
        'shots': [
            ('img/jobs/condo-bedroom-1.jpg', 'Bedroom', 'Second-story condo bedroom with the subfloor removed and trusses exposed'),
            ('img/jobs/condo-bedroom-2.jpg', 'Second bedroom', 'Large condo bedroom with the subfloor removed and trusses exposed'),
        ],
    },
    'condo-hall': {
        'title': 'Two-Story Condo: Hallway Subfloor', 'height': 1200,
        'caption': 'The upstairs hallway opened up from end to end.',
        'shots': [
            ('img/jobs/condo-hall-1.jpg', 'Hallway', 'Upstairs condo hallway with the subfloor removed'),
            ('img/jobs/condo-hall-2.jpg', 'Hallway to bedroom', 'Upstairs condo hallway and bedroom with the subfloor removed'),
        ],
    },
    'condo-drywall': {
        'title': 'Two-Story Condo: Drywall Removal', 'height': 900,
        'caption': 'Ceiling and wall drywall cut out around the kitchen.',
        'shots': [
            ('img/jobs/condo-ceiling.jpg', 'Kitchen ceiling and walls', 'Condo kitchen with ceiling and wall drywall removed and framing exposed'),
        ],
    },
    'scrap-metal': {
        'title': 'Scrap Metal Removal', 'height': 900,
        'caption': 'Copper wire, pipe, and old motors loaded up for pickup.',
        'shots': [
            ('img/jobs/scrap-metal.jpg', 'Loaded up', 'Copper wire, copper pipe, and electric motors loaded for scrap metal removal'),
        ],
    },
    'property-1': {
        'title': 'Full Property Cleanup', 'height': 900,
        'caption': 'Dumped trash raked up and hauled out of the woods.',
        'shots': [
            ('img/jobs/property-before-1.jpg', 'Before', 'Wooded lot covered in dumped trash with a mattress and old sofa'),
            ('img/jobs/property-during.jpg', 'During', 'Trash raked into piles beside large bins during a property cleanup'),
            ('img/jobs/property-after-1.jpg', 'After', 'The same wooded lot cleared down to bare ground after a property cleanup'),
        ],
    },
    'property-2': {
        'title': 'Full Property Cleanup: Dumped Furniture', 'height': 900,
        'caption': 'Mattress, sofa, and scattered trash removed.',
        'shots': [
            ('img/jobs/property-before-2.jpg', 'Before', 'Mattress, sofa, and trash dumped at the edge of the woods'),
            ('img/jobs/property-before-3.jpg', 'Before', 'Dumped sofa and mattress surrounded by trash at a wooded property'),
            ('img/jobs/property-after-2.jpg', 'After', 'Wooded area clear of trash after a property cleanup'),
        ],
    },
    'construction': {
        'title': 'Construction Debris Cleanup', 'height': 900,
        'caption': 'Lumber scraps, plywood, and old decking hauled off the lawn.',
        'shots': [
            ('img/jobs/construction-before.jpg', 'Before', 'Pile of lumber scraps, plywood, and old decking in a yard'),
            ('img/jobs/construction-after.jpg', 'After', 'Yard cleared after a construction debris cleanup'),
        ],
    },
    'moveout-bath': {
        'title': 'Move-Out Cleaning: Bathroom', 'height': 1200,
        'caption': 'Floors swept and scrubbed, counters and fixtures wiped down.',
        'shots': [
            ('img/jobs/moveout-bath-before.jpg', 'Before', 'Bathroom with dirt and debris across the tile floor before a move-out cleaning'),
            ('img/jobs/moveout-bath-after.jpg', 'After', 'The same bathroom with a clean tile floor after a move-out cleaning'),
        ],
    },
    'moveout-tub': {
        'title': 'Move-Out Cleaning: Tub', 'height': 900,
        'caption': 'Built-up grime scrubbed out of the tub.',
        'shots': [
            ('img/jobs/moveout-tub-before.jpg', 'Before', 'Bathtub with heavy grime before a move-out cleaning'),
            ('img/jobs/moveout-tub-after.jpg', 'After', 'The same bathtub scrubbed clean after a move-out cleaning'),
        ],
    },
    'moveout-sink': {
        'title': 'Move-Out Cleaning: Kitchen Sink', 'height': 900,
        'caption': 'Stains and food debris cleaned out of the sink.',
        'shots': [
            ('img/jobs/moveout-sink-before.jpg', 'Before', 'Stained kitchen sink with debris before a move-out cleaning'),
            ('img/jobs/moveout-sink-after.jpg', 'After', 'The same kitchen sink after a move-out cleaning'),
        ],
    },
    'moveout-bedroom': {
        'title': 'Move-Out Cleaning: Bedroom', 'height': 900,
        'caption': 'Debris swept up and the floor mopped.',
        'shots': [
            ('img/jobs/moveout-bedroom-before.jpg', 'Before', 'Empty bedroom with debris on the floor before a move-out cleaning'),
            ('img/jobs/moveout-bedroom-after.jpg', 'After', 'The same bedroom with a freshly mopped floor'),
        ],
    },
    'moveout-rooms': {
        'title': 'Move-Out Cleaning: Kitchen & Second Bedroom', 'height': 900,
        'caption': 'Counters, cabinet fronts, appliances, and floors cleaned.',
        'shots': [
            ('img/jobs/moveout-kitchen.jpg', 'Kitchen, after', 'Clean white kitchen cabinets, counters, and sink after a move-out cleaning'),
            ('img/jobs/moveout-stove.jpg', 'Stove, after', 'Clean stove and microwave after a move-out cleaning'),
            ('img/jobs/moveout-bedroom-2.jpg', 'Bedroom, after', 'Empty bedroom with a clean floor after a move-out cleaning'),
        ],
    },
    'flooring': {
        'title': 'Whole-House Cleanout & Demolition: Living Room', 'height': 900,
        'caption': 'First we cleared the furniture and junk, then pulled up the old flooring.',
        'shots': [
            ('img/jobs/flooring-removal-before.jpg', 'Before', 'Living room full of old furniture and junk before removal'),
            ('img/jobs/flooring-removal-cleared.jpg', 'Junk cleared', 'Living room emptied of furniture, with worn stained flooring still in place'),
            ('img/jobs/flooring-removal-after.jpg', 'Flooring out', 'Living room with the old flooring removed down to the wood boards beneath'),
        ],
    },
    # Same house as 'flooring' above: cleanout, then flooring and wall tear-out.
    'house-den': {
        'title': 'Whole-House Cleanout & Demolition: Den', 'height': 1200,
        'caption': 'Furniture and boxes cleared, then the wall paneling and flooring torn out.',
        'shots': [
            ('img/jobs/house-den-before.jpg', 'Before', 'Room with paneled walls, old furniture, and boxes before the cleanout'),
            ('img/jobs/house-den-after.jpg', 'After', 'The same room with walls opened to the studs and old flooring removed'),
        ],
    },
    'house-bathroom': {
        'title': 'Whole-House Cleanout & Demolition: Bathroom', 'height': 1200,
        'caption': 'Tub, vanity, and rotted flooring torn out.',
        'shots': [
            ('img/jobs/house-bathroom-before.jpg', 'Before', 'Bathroom with a blue tub, old vanity, and a rotted hole in the floor'),
            ('img/jobs/house-bathroom-after.jpg', 'After', 'The same bathroom with tub, vanity, and damaged flooring removed, showing the floor joists'),
        ],
    },
    'house-bedroom': {
        'title': 'Whole-House Cleanout & Demolition: Bedroom', 'height': 1200,
        'caption': 'Trash and furniture hauled off and the old flooring pulled up.',
        'shots': [
            ('img/jobs/house-bedroom-before.jpg', 'Before', 'Bedroom with dark, worn flooring, a desk, and trash bags'),
            ('img/jobs/house-bedroom-after.jpg', 'After', 'The same bedroom cleared, with old flooring removed down to the boards beneath'),
        ],
    },
    'house-second-bedroom': {
        'title': 'Whole-House Cleanout & Demolition: Second Bedroom', 'height': 1200,
        'caption': 'Everything left behind cleared out and the old flooring pulled up.',
        'shots': [
            ('img/jobs/house-second-bedroom-before.jpg', 'Before', 'Bedroom with a vanity desk, trash bag, and belongings on worn flooring'),
            ('img/jobs/house-second-bedroom-after.jpg', 'After', 'The same bedroom cleared, with old flooring removed down to the boards beneath'),
        ],
    },
    'house-deck': {
        'title': 'Whole-House Cleanout & Demolition: Back Deck', 'height': 900,
        'caption': 'A deck piled with furniture, trash, and debris, cleared off completely.',
        'shots': [
            ('img/jobs/house-deck-before.jpg', 'Before', 'Covered back deck piled with furniture, trash bags, and debris'),
            ('img/jobs/house-deck-after.jpg', 'After', 'The same covered deck completely cleared'),
        ],
    },
    'house-more': {
        'title': 'Whole-House Cleanout & Demolition: More Rooms', 'height': 900,
        'caption': 'The kitchen before we started, plus the entry and hallway with the old flooring out.',
        'shots': [
            ('img/jobs/house-kitchen-before.jpg', 'Kitchen, before', 'Kitchen with old cabinets and a dresser before the job'),
            ('img/jobs/house-entry-after.jpg', 'Entry, after', 'Front entry with old flooring removed'),
            ('img/jobs/house-hallway-after.jpg', 'Hallway, after', 'Hallway with old flooring removed'),
        ],
    },
    'basement': {
        'title': 'Basement Demolition', 'height': 1200,
        'caption': 'Drywall, kitchen cabinets, and plumbing removed from a basement.',
        'shots': [
            ('img/jobs/basement-demolition-after.jpg', 'After', 'Basement after demolition with exposed wall studs and a cleared concrete floor'),
        ],
    },
    'shed': {
        'title': 'Shed Demolition', 'height': 1200,
        'caption': 'Old shed torn down and hauled off, leaving the yard clear.',
        'shots': [
            ('img/jobs/shed-demolition-before.jpg', 'Before', 'Old weathered backyard shed before demolition'),
            ('img/jobs/shed-demolition-after.jpg', 'After', 'Cleared ground where the old shed stood'),
        ],
    },
    'hot-tub': {
        'title': 'Hot Tub Removal', 'height': 900,
        'caption': 'Old wood-sided hot tub removed, leaving a clear concrete pad.',
        'shots': [
            ('img/jobs/hot-tub-removal-before.jpg', 'Before', 'Old wood-sided hot tub in a backyard before removal'),
            ('img/jobs/hot-tub-removal-after.jpg', 'After', 'Empty concrete pad after the hot tub was removed'),
        ],
    },
    'storage': {
        'title': 'Storage Cleanout', 'height': 1200,
        'caption': 'Furniture, a mattress, and boxes hauled out, with the hallway left clear.',
        'shots': [
            ('img/jobs/storage-cleanout-before.jpg', 'Before', 'Storage facility hallway lined with furniture, a mattress, and boxes'),
            ('img/jobs/storage-cleanout-after.jpg', 'After', 'Same storage facility hallway completely cleared'),
        ],
    },
    'commercial': {
        'title': 'Commercial Property Cleanup', 'height': 1200,
        'caption': 'Trash and cardboard cleared from the grounds of a commercial property.',
        'shots': [
            ('img/jobs/commercial-cleanup-before.jpg', 'Before', 'Drainage area at a commercial property filled with trash and cardboard'),
            ('img/jobs/commercial-cleanup-after.jpg', 'After', 'Same drainage area after the trash was cleared'),
        ],
    },
    'commercial-lot': {
        'title': 'Commercial Property Cleanup: Dumpster Area', 'height': 900,
        'caption': 'Overflow trash and cardboard cleared from around the dumpsters and parking lot.',
        'shots': [
            ('img/jobs/lot-overflow-before.jpg', 'Before', 'Cardboard and trash bags piled beside a commercial dumpster'),
            ('img/jobs/lot-dumpster-before.jpg', 'Before', 'Trash covering the ground around commercial dumpsters'),
            ('img/jobs/lot-dumpster-after.jpg', 'After', 'The same dumpster area cleared of trash after a commercial property cleanup'),
        ],
    },
    'tires': {
        'title': 'Tire Removal', 'height': 900,
        'caption': 'A large pile of used tires loaded up and hauled away.',
        'shots': [
            ('img/jobs/tire-removal-before.jpg', 'Before', 'Large pile of used tires outside a garage'),
            ('img/jobs/tire-removal-loaded.jpg', 'Loaded', 'Used tires loaded in a Junk Busters dump trailer'),
        ],
    },
    # One whole-home cleanout, room by room.
    'home-large-bedroom': {
        'title': 'Full Home Cleanout: Large Bedroom', 'height': 1200,
        'caption': 'Furniture, clothes, and boxes cleared out, right down to an empty room.',
        'shots': [
            ('img/jobs/home-large-bedroom-before.jpg', 'Before', 'Large bedroom filled with furniture, drawers, clothes, and boxes before a full home cleanout'),
            ('img/jobs/home-large-bedroom-after.jpg', 'After', 'The same large bedroom completely empty after the cleanout'),
        ],
    },
    'home-bedroom': {
        'title': 'Full Home Cleanout: Second Bedroom', 'height': 1200,
        'caption': 'Bed, bookshelf, luggage, and an old TV all hauled away.',
        'shots': [
            ('img/jobs/home-bedroom-before.jpg', 'Before', 'Bedroom crowded with a bed, bookshelf, luggage, and an old TV'),
            ('img/jobs/home-bedroom-after.jpg', 'After', 'The same bedroom empty after the cleanout'),
        ],
    },
    'home-small-bedroom': {
        'title': 'Full Home Cleanout: Third Bedroom', 'height': 1200,
        'caption': 'Shelves, books, bins, and broken furniture removed.',
        'shots': [
            ('img/jobs/home-small-bedroom-before.jpg', 'Before', 'Small bedroom piled with books, bins, and broken furniture'),
            ('img/jobs/home-small-bedroom-after.jpg', 'After', 'The same small bedroom empty after the cleanout'),
        ],
    },
    'home-bathroom': {
        'title': 'Full Home Cleanout: Bathroom', 'height': 900,
        'caption': 'Everything left behind in the bathroom cleared out.',
        'shots': [
            ('img/jobs/home-bathroom-before.jpg', 'Before', 'Bathroom cluttered with towels, bins, and toiletries'),
            ('img/jobs/home-bathroom-after.jpg', 'After', 'The same bathroom cleared after the cleanout'),
        ],
    },
    'home-kitchen': {
        'title': 'Full Home Cleanout: Kitchen & Laundry', 'height': 900,
        'caption': 'Refrigerator, dryer, desk, and clutter hauled out.',
        'shots': [
            ('img/jobs/home-kitchen-before.jpg', 'Before', 'Kitchen area with a refrigerator, desk, and clutter, and a dryer in the laundry room behind'),
            ('img/jobs/home-kitchen-after.jpg', 'Kitchen after', 'Kitchen cleared after the cleanout'),
            ('img/jobs/home-laundry-after.jpg', 'Laundry after', 'Laundry room empty after the cleanout'),
        ],
    },
    'home-finished': {
        'title': 'Full Home Cleanout: Finished Rooms', 'height': 900,
        'caption': 'More of the same home once the job was done.',
        'shots': [
            ('img/jobs/home-living-room-after.jpg', 'Living room', 'Empty living room after a full home cleanout'),
            ('img/jobs/home-room-after.jpg', 'Bedroom', 'Empty bedroom after a full home cleanout'),
            ('img/jobs/home-second-bathroom-after.jpg', 'Bathroom', 'Second bathroom cleared after a full home cleanout'),
        ],
    },
    'estate-kitchen': {
        'title': 'Estate Cleanout: Kitchen', 'height': 1200,
        'caption': 'Counters, cabinets, and pantry emptied, then the kitchen cleaned.',
        'shots': [
            ('img/jobs/estate-kitchen-before.jpg', 'Before', 'Kitchen counters covered in dishes and cleaning supplies before an estate cleanout'),
            ('img/jobs/estate-kitchen-after.jpg', 'After', 'The same kitchen emptied and cleaned after an estate cleanout'),
        ],
    },
    'estate-appliances': {
        'title': 'Estate Cleanout: Behind the Appliances', 'height': 1200,
        'caption': 'This home had roaches, so we pulled the appliances out and cleaned behind them too.',
        'shots': [
            ('img/jobs/estate-stove-during.jpg', 'Behind the Stove, During', 'Junk Busters crew member vacuuming roach debris from the wall and floor behind a stove'),
            ('img/jobs/estate-fridge-after.jpg', 'Fridge Space, After', 'Clean floor and wall in the refrigerator space after an estate cleaning'),
        ],
    },
    'estate-living': {
        'title': 'Estate Cleanout: Living Room', 'height': 1200,
        'caption': 'Sofas, boxes, and furniture hauled out of a home with heavy urine damage.',
        'shots': [
            ('img/jobs/estate-living-before.jpg', 'Before', 'Living room with red sofas and boxes on stained carpet before an estate cleanout'),
            ('img/jobs/estate-living-after.jpg', 'After', 'The same living room emptied after an estate cleanout'),
        ],
    },
    'estate-bedroom': {
        'title': 'Estate Cleanout: Bedroom', 'height': 1200,
        'caption': 'Bed, dresser, and everything on the floor cleared out.',
        'shots': [
            ('img/jobs/estate-bedroom-before.jpg', 'Before', 'Bedroom with a bed, lamps, and dresser before an estate cleanout'),
            ('img/jobs/estate-bedroom-after.jpg', 'After', 'The same bedroom empty after an estate cleanout'),
        ],
    },
    'estate-laundry': {
        'title': 'Estate Cleanout: Laundry Room', 'height': 1200,
        'caption': 'Washer and dryer moved out and the room cleaned.',
        'shots': [
            ('img/jobs/estate-laundry-before.jpg', 'Before', 'Laundry room with washer, dryer, and trash before an estate cleanout'),
            ('img/jobs/estate-laundry-after.jpg', 'After', 'The same laundry room empty after an estate cleanout'),
        ],
    },
    'estate-tub': {
        'title': 'Estate Cleanout: Bathroom', 'height': 1200,
        'caption': 'Pet supplies and belongings removed, then the tub, tile, and floor cleaned.',
        'shots': [
            ('img/jobs/estate-tub-before.jpg', 'Before', 'Bathroom tub with pet food, a litter box, and a rug before an estate cleaning'),
            ('img/jobs/estate-tub-after.jpg', 'After', 'The same tub and tile after an estate cleaning'),
        ],
    },
    'estate-baths': {
        'title': 'Estate Cleanout: Finished Bathrooms', 'height': 1200,
        'caption': 'Shower glass, tile, sink, and counter after cleaning.',
        'shots': [
            ('img/jobs/estate-shower-after.jpg', 'Shower', 'Tiled shower with glass door after an estate cleaning'),
            ('img/jobs/estate-vanity-after.jpg', 'Vanity', 'Bathroom vanity and mirror after an estate cleaning'),
        ],
    },
    'estate-garage': {
        'title': 'Estate Cleanout: Garage', 'height': 675,
        'caption': 'A garage full of boxes, bins, and furniture, cleared down to the floor.',
        'shots': [
            ('img/jobs/estate-garage-before.jpg', 'Before', 'Garage floor covered in boxes, bins, and household items before an estate cleanout'),
            ('img/jobs/estate-garage-crew.jpg', 'On the Job', 'Junk Busters crew member in a yellow company shirt in front of a full garage'),
            ('img/jobs/estate-garage-after.jpg', 'After', 'The same garage cleared to its checkered floor after an estate cleanout'),
        ],
    },
}

HOUSE_DEMOLITION = ['flooring'] + [k for k in JOB_PHOTOS if k.startswith('house-')]
HOME_CLEANOUT = [k for k in JOB_PHOTOS if k.startswith('home-')]
ESTATE = [k for k in JOB_PHOTOS if k.startswith('estate-')]

EVICTION = ['evict-yard', 'evict-back', 'kitchen', 'evict-dining', 'evict-bedrooms', 'evict-more']

FULL_GUT = ['gut-front', 'gut-back']
CONDO_DEMOLITION = [k for k in JOB_PHOTOS if k.startswith('condo-')]
MOVE_OUT = [k for k in JOB_PHOTOS if k.startswith('moveout-')]
BIOHAZARD = [k for k in JOB_PHOTOS if k.startswith('bio-')]

SERVICE_JOBS = {
    'biohazard-cleanup': BIOHAZARD,
    'move-in-move-out-cleaning': [*MOVE_OUT, 'bio-bathroom', 'bio-rooms', 'estate-kitchen', 'estate-appliances', 'estate-laundry', 'estate-tub', 'estate-baths'],
    'scrap-metal-pickup': ['scrap-metal'],
    'eviction-clean-out': EVICTION,
    'estate-clean-out': [*ESTATE, *HOME_CLEANOUT],
    'estate-hoarder-cleanout': [*BIOHAZARD, 'hoarder-garage', *ESTATE, *HOME_CLEANOUT],
    'garage-clean-out': ['hoarder-garage', 'estate-garage'],
    'light-demolition': [*FULL_GUT, *CONDO_DEMOLITION, 'kitchen', 'evict-dining', 'bio-hall', 'bio-floors', 'shed', *HOUSE_DEMOLITION, 'basement'],
    'hot-tub-removal': ['hot-tub'],
    'storage-unit-clean-out': ['storage'],
    'property-manager-hub': [*BIOHAZARD, 'property-1', 'property-2', 'evict-yard', 'commercial', 'commercial-lot', *CONDO_DEMOLITION, *HOUSE_DEMOLITION],
    'junk-removal': ['estate-garage', 'property-1', 'property-2', 'construction', 'evict-yard', 'flooring', 'tires', 'commercial', 'commercial-lot'],
}

SERVICES = {
    'junk-removal': {
        'slug': 'junk-removal',
        # The homepage owns "junk removal" and "near me". This page targets item and
        # customer-type searches so the two do not compete (they shared a headline).
        'title': 'Junk Removal Services',
        'seo_title': 'Furniture, Appliance & Junk Removal in Middle TN',
        'hero_h1': 'Furniture, Appliance & Junk Removal Services in Middle TN & Southern KY',
        'hero_sub': 'Couches, appliances, mattresses, office furniture, and debris picked up from homes and businesses. We do the lifting, loading, and hauling, and you only pay for the space you fill.',
        'meta_desc': 'Furniture removal, appliance pickup, office cleanouts & debris removal in Middle TN & Southern KY. From $150, and you only pay for the space you fill. 615-881-2505.',
        'meta_keywords': 'furniture removal Nashville, couch removal, appliance removal Middle Tennessee, office furniture removal, commercial junk removal, debris removal, junk removal Clarksville TN, junk removal Bowling Green KY, junk hauling Middle Tennessee, appliance removal Nashville, furniture hauling Clarksville, residential junk pickup Bowling Green, junk removal Davidson County, junk removal Robertson County, junk removal Montgomery County, same day junk removal Nashville',
        'section1_title': 'We Load It, Haul It, and Clean Up After',
        'section1_body': [
            'Point at what needs to go and we take it from there. Our crew carries items out of the house, garage, attic, or yard, loads the trailer, and sweeps up before leaving. You do not need to drag anything to the curb.',
            'Pricing is based on volume and prorated. A single item or minimum pickup is $150, and a full 20 cubic yard trailer is $875. If your load falls between two sizes, so does your price. We confirm the cost with you before we load anything. <a href="/pricing/" style="color:var(--yellow-dark);font-weight:600;">See full pricing</a>.',
        ],
        'cards_title': 'What We Haul Away',
        'yellow_cards': [
            {'title': 'Furniture and Mattresses', 'body': 'Sofas, sectionals, beds, dressers, tables, desks, and mattresses, including the heavy pieces on an upper floor or in a basement.'},
            {'title': 'Appliances and Electronics', 'body': 'Washers, dryers, stoves, dishwashers, TVs, and computers. Refrigerators, freezers, and AC units need the freon removed by a certified tech first. Call us and we can advise.'},
            {'title': 'Construction and Renovation Debris', 'body': 'Drywall, lumber, flooring, cabinets, tile, shingles, and concrete. Heavy debris fills a trailer by weight sooner than by space, so it is priced differently.'},
            {'title': 'Yard Waste and Outdoor Junk', 'body': 'Brush, old playsets, patio furniture, tires, grills, and whatever has collected behind the shed.'},
        ],
        'trust_body': 'Junk Busters is locally owned and based in Orlinda, TN. Send a photo or call 615-881-2505 for a free estimate. Same-day and next-day pickups are often available.',
        'local_areas': ['Nashville, TN', 'Hendersonville, TN', 'Gallatin, TN', 'Goodlettsville, TN', 'White House, TN', 'Springfield, TN', 'Portland, TN', 'Franklin, KY', 'Orlinda, TN'],
        'faqs': [
            {'q': 'How is junk removal priced?', 'a': 'Pricing is volume-based and prorated: you are only charged for the trailer space you fill, with a $150 minimum. Single items and minimum pickups are $150 (up to 2 cu. yd.), 1/4 trailer is $265, 1/2 is $475, 3/4 is $675, and a full 20 cu. yd. trailer is $875. Sumner and Robertson County customers get 10% off. Other factors include weight (heavy construction debris costs more due to rising landfill tipping fees across Middle TN), item type (mattresses, hot tubs, and tires carry disposal surcharges), and access difficulty. We quote upfront before we lift a finger.'},
            {'q': 'Do you offer same-day pickup?', 'a': "Yes, subject to availability. Call 615-881-2505 by mid-morning and we'll do our best to fit you in the same day. Next-business-day slots are almost always available."},
            {'q': 'What items do you NOT take?', 'a': "We don't haul gasoline, pesticides, pool chemicals, car batteries, propane tanks, or asbestos. Refrigerators, freezers, and AC units must have the freon removed by a certified tech first. We do take paint, motor oil, tires, bed bug items, and biohazard jobs such as animal waste, blood, and sewage. Bed bug and biohazard work costs more. Call us if you're unsure about a specific item."},
            {'q': 'Do you donate or recycle what you haul?', 'a': 'Yes. We sort loads and divert usable items to local donation centers and recyclers when possible.'},
            {'q': 'What payment methods do you accept?', 'a': 'Cash, check, and all major credit/debit cards. Payment is collected on-site after the job is complete.'},
        ],
    },

    'fence-removal': {
        'slug': 'fence-removal',
        'title': 'Fence Removal',
        'seo_title': 'Fence Removal & Haul-Away in Nashville & Middle TN',
        'hero_h1': 'Fence Removal in Nashville, Middle TN & Southern KY',
        'hero_sub': 'Wood, chain-link, metal, and vinyl fences taken down and hauled away, posts included.',
        'meta_desc': 'Fence removal in Nashville, Middle TN & Southern KY. Wood, chain-link, metal & vinyl fences torn down and hauled away, posts included. Free estimate: 615-881-2505.',
        'meta_keywords': 'fence removal Nashville TN, fence removal Clarksville TN, fence removal Bowling Green KY, wood fence disposal Middle Tennessee, vinyl fence removal Nashville, chain-link fence disposal Clarksville, property line clearing Bowling Green, fence removal Robertson County, fence hauling Middle TN',
        'section1_title': 'Old Fence Out, Yard Ready for What Is Next',
        'section1_body': [
            'A leaning or rotted fence is hard to get rid of yourself. The panels are bulky, the posts are often set in concrete, and trash pickup will not take any of it. We take down the whole run, load it, and haul it off in one job.',
            'We remove fences for homeowners replacing an old one, landlords cleaning up a rental, and businesses clearing a property line. We can take out the full fence or only the damaged section.',
        ],
        'cards_title': 'What Is Included',
        'yellow_cards': [
            {'title': 'Panels, Rails, and Gates', 'body': 'We take down wood pickets, privacy panels, chain-link, metal, and vinyl, along with the gates and hardware.'},
            {'title': 'Posts', 'body': 'Posts are pulled from the ground, or cut flush if they are set in concrete. Tell us which you need, especially if a new fence is going in the same line.'},
            {'title': 'Haul-Away and Cleanup', 'body': 'Everything goes on our trailer, including loose boards and wire. Metal is recycled when possible.'},
        ],
        'trust_body': 'Send us a photo and the rough length of your fence, or call 615-881-2505 for a free estimate.',
        'local_areas': ['Nashville, TN', 'Hendersonville, TN', 'Gallatin, TN', 'Goodlettsville, TN', 'White House, TN', 'Springfield, TN', 'Portland, TN', 'Franklin, KY', 'Orlinda, TN'],
        'faqs': [
            {'q': 'Do you remove the fence posts too?', 'a': 'Yes. We pull posts from the ground where we can. Posts set in concrete can be cut flush instead. Let us know if you are installing a new fence so we can plan for it.'},
            {'q': 'What types of fence do you remove?', 'a': 'Wood, chain-link, metal, and vinyl, on residential, rental, and commercial properties.'},
            {'q': 'How much does fence removal cost?', 'a': 'It depends on the length and type of fence, how the posts are set, and how close we can get the trailer. We give you a price before any work starts, and estimates are free.'},
            {'q': 'Should I check anything before the fence comes down?', 'a': 'Make sure the fence is yours to remove. If it sits on a shared property line, talk with your neighbor first. Pets will also need another place to stay that day.'},
        ],
    },

    'estate-clean-out': {
        'slug': 'estate-clean-out',
        'title': 'Estate Clean-Out',
        'seo_title': 'Estate Cleanout Services in Nashville & Middle TN',
        'hero_h1': 'Estate Cleanouts in Nashville, Middle TN & Southern KY',
        'hero_sub': 'We empty the whole home, room by room, so your family, executor, or realtor can take the next step.',
        'meta_desc': 'Estate cleanouts in Nashville, Middle TN & Southern KY. Whole homes emptied room by room with care. Free in-person walk-through. Call Junk Busters: 615-881-2505.',
        'meta_keywords': 'estate clean out Nashville TN, estate cleanout Clarksville TN, estate cleanout Bowling Green KY, probate cleanout Nashville, real estate readiness Middle TN, senior downsizing help Clarksville, estate cleanout Davidson County, estate cleanout Robertson County, full estate clearing Middle Tennessee',
        'section1_title': "Help Clearing a Loved One's Home",
        'section1_body': [
            'Emptying a family home is a lot to take on, especially when you are grieving, live out of town, or have a closing date coming up. We handle the physical work: furniture, clothing, kitchens, attics, garages, and sheds.',
            'You decide what stays. Before we start, we walk through the home with you and mark anything to keep, donate, or have appraised. If we come across photos, paperwork, or something that looks important, we set it aside for you.',
        ],
        'cards_title': 'How an Estate Cleanout Works',
        'yellow_cards': [
            {'title': '1. Free Walk-Through', 'body': 'We see the home in person, talk about your timeline, and give you a price before any work begins.'},
            {'title': '2. Set Aside What Matters', 'body': 'You mark what to keep. Family members can take their items before our crew starts.'},
            {'title': '3. Clear Every Room', 'body': 'We carry out and load everything else, from the attic to the garage. Usable items can go to local donation centers.'},
            {'title': '4. Final Walk-Through', 'body': 'We sweep up and walk the home with you, so it is ready for cleaning, repairs, or a listing.'},
        ],
        'trust_body': 'Call 615-881-2505 to schedule a free walk-through. If the home is heavily filled, see our <a href="/estate-hoarder-cleanout/" style="color:inherit;text-decoration:underline;">hoarder cleanout page</a>.',
        'local_areas': ['Nashville, TN', 'Hendersonville, TN', 'Gallatin, TN', 'Goodlettsville, TN', 'White House, TN', 'Springfield, TN', 'Portland, TN', 'Franklin, KY'],
        'faqs': [
            {'q': 'How long does an estate cleanout take?', 'a': "Most single-family homes: 1–2 days. Larger estates with multiple outbuildings or decades of accumulation can take 2–4 days. We'll walk the property and give you a realistic timeline on the spot."},
            {'q': 'How do you handle sentimental or high-value items?', 'a': 'We move only what you designate for removal. Items you want kept, donated, or appraised are flagged before we start — we never make those decisions for you. We can coordinate pickup with local estate sale companies or appraisers.'},
            {'q': 'Can you work alongside a realtor or probate attorney?', 'a': "Absolutely. We're experienced in time-sensitive estate situations and work around realtor showings, attorney walkthroughs, and court-ordered deadlines. We provide before/after documentation on request."},
            {'q': 'Do you donate usable furniture and household goods?', 'a': "Yes, we coordinate with local charities and donation centers. We'll sort and load donated items separately and provide a general receipt on request."},
            {'q': 'What does an estate cleanout cost?', 'a': 'Estate cleanouts are priced by a free in-person walk-through, because every property is different. A full estate can easily be 40–60+ cubic yards and can run $2,000 or more depending on volume, access, and heavy items. Landfill tipping fees — which have risen significantly across Middle TN — factor into larger loads. We quote upfront with no hidden fees.'},
        ],
    },

    'eviction-clean-out': {
        'slug': 'eviction-clean-out',
        'title': 'Eviction Clean-Out',
        'seo_title': 'Eviction Cleanout Services in Nashville & Middle TN',
        'hero_h1': 'Eviction Cleanouts in Nashville, Middle TN & Southern KY',
        'hero_sub': 'Furniture, trash, and belongings cleared out so you can clean, repair, and re-rent. Serving Nashville, Middle TN, and Southern KY.',
        'meta_desc': 'Eviction cleanouts for landlords in Nashville, Middle TN & Southern KY. Units cleared fast, before & after photos available. Free estimate: 615-881-2505.',
        'meta_keywords': 'eviction clean out Nashville TN, eviction cleanout Clarksville TN, eviction cleanout Bowling Green KY, property manager services Nashville, rapid turnover cleanout Clarksville, tenant debris removal Bowling Green, landlord junk removal Middle Tennessee, eviction debris removal Davidson County',
        'section1_title': 'Get Your Rental Back in Shape',
        'section1_body': [
            'When a tenant leaves a unit full, every day it sits is lost rent. We clear apartments, houses, garages, and yards, and haul all of it away in as few trips as possible.',
            "Call us once you have legal possession of the property and the tenant's belongings can be removed. We can meet you there or work with your on-site staff, and next-day scheduling is often available.",
        ],
        'cards_title': 'What We Take Care Of',
        'yellow_cards': [
            {'title': 'Full Unit Clear-Out', 'body': 'Furniture, mattresses, appliances, clothing, food, and bagged or loose trash, from every room and closet.'},
            {'title': 'Yards, Garages, and Sheds', 'body': 'Items left in the driveway, back yard, or outbuildings are cleared in the same job.'},
            {'title': 'Tear-Out if You Need It', 'body': 'Damaged cabinets, flooring, or built-ins can be <a href="/light-demolition/">removed by our demolition crew</a> while we are there.'},
            {'title': 'Photos for Your Records', 'body': 'Ask for before and after photos and a summary of what was removed.'},
        ],
        'trust_body': 'Tell us the address, the size of the unit, and your deadline. Call 615-881-2505 for a free estimate.',
        'local_areas': ['Nashville, TN', 'Hendersonville, TN', 'Gallatin, TN', 'Goodlettsville, TN', 'White House, TN', 'Springfield, TN', 'Portland, TN', 'Franklin, KY'],
        'faqs': [
            {'q': 'How fast can you turn around an eviction cleanout?', 'a': 'We offer next-day and often same-day scheduling for eviction cleanouts. We know landlords and property managers are often on tight legal timelines. Call 615-881-2505 and tell us your situation.'},
            {'q': 'Do you handle biohazard situations?', 'a': 'Yes. We clear units with animal waste, urine-damaged flooring, and bed bugs, then clean and sanitize them. We also handle blood, sewage, and needles. All of it costs more than a standard eviction cleanout, so tell us what is there when you call. See our biohazard cleanup page for details. We do not remove mold or asbestos.'},
            {'q': 'Do you work directly with property managers?', 'a': "Yes. We've worked with individual landlords, property management companies, and real estate investors across Tennessee and Southern Kentucky. We can invoice the management company directly and coordinate access with your on-site staff."},
            {'q': 'Do you provide documentation?', 'a': 'We can provide before/after photos and a written summary of what was removed. This is useful for security deposit disputes and property condition records.'},
        ],
    },

    'foreclosure-clean-out': {
        'slug': 'foreclosure-clean-out',
        'title': 'Foreclosure Clean-Out',
        'seo_title': 'Foreclosure & REO Cleanouts in Nashville & Middle TN',
        'hero_h1': 'Foreclosure & REO Cleanouts in Nashville, Middle TN & Southern KY',
        'hero_sub': 'Trash-outs for bank-owned homes, with photos for your file. We work with REO agents, asset managers, and investors.',
        'meta_desc': 'Foreclosure & REO trash-outs in Nashville, Middle TN & Southern KY. Homes, garages & yards cleared, before & after photos included. Call 615-881-2505.',
        'meta_keywords': 'foreclosure clean out Nashville TN, foreclosure cleanout Clarksville TN, foreclosure cleanout Bowling Green KY, bank-owned property clearing Nashville, trash-out services Clarksville, REO yard cleanup Middle Tennessee, REO property junk removal Nashville, foreclosure cleanout Southern KY',
        'section1_title': 'From Abandoned to Ready to List',
        'section1_body': [
            'Foreclosed homes often come with everything the last owner left behind: furniture, appliances, trash, and an overgrown yard. We clear the inside and outside of the property so inspections, repairs, and listing photos can move ahead.',
            'We are used to working with people who are not on site. Send us the access details and we will document the property before we start and after we finish.',
        ],
        'cards_title': 'What a Foreclosure Trash-Out Covers',
        'yellow_cards': [
            {'title': 'Interior Trash-Out', 'body': 'Furniture, appliances, personal property, and debris removed from every room, attic, and basement.'},
            {'title': 'Garage and Yard', 'body': 'Outbuildings, dumped trash, brush, and leftover materials around the property.'},
            {'title': 'Photo Documentation', 'body': 'Before and after photos come standard on foreclosure and REO jobs.'},
            {'title': 'Volume-Based Price', 'body': 'You pay for the space the load fills, and we walk the property before quoting.'},
        ],
        'trust_body': 'Have a property that needs clearing? Call 615-881-2505 with the address and your deadline. Asbestos, mold, and chemicals need a licensed specialist, and we will let you know if we see any.',
        'local_areas': ['Nashville, TN', 'Hendersonville, TN', 'Gallatin, TN', 'Goodlettsville, TN', 'White House, TN', 'Springfield, TN', 'Portland, TN', 'Franklin, KY'],
        'faqs': [
            {'q': 'Can you coordinate with a bank or asset manager?', 'a': "Yes. We're experienced working with REO asset managers, bank-assigned property managers, and listing agents. We can coordinate access, provide itemized removal reports, and turn properties over quickly."},
            {'q': 'What about abandoned vehicles on the property?', 'a': "Abandoned vehicles require a title or legal authorization to remove — we'll advise you on the process, but we don't tow vehicles ourselves. We handle all other property contents."},
            {'q': 'Do you provide before/after photos?', 'a': 'Yes, always. Documentation is standard on foreclosure and REO cleanouts for liability and condition records.'},
            {'q': 'How is a foreclosure cleanout priced?', 'a': 'Volume and access, same as any load. Foreclosures often have more heavy debris (appliances, construction materials) which increases disposal costs. We walk every property before quoting.'},
        ],
    },

    'bulk-cardboard-removal': {
        'slug': 'bulk-cardboard-removal',
        'title': 'Bulk Cardboard Removal & Pickup',
        'seo_title': 'Bulk Cardboard Removal & Pickup in Nashville & Middle TN',
        'hero_h1': 'Bulk Cardboard Removal & Pickup in Nashville & Middle TN',
        'hero_sub': 'One-time or scheduled cardboard pickup for stores, warehouses, offices, and new homeowners in Middle TN and Southern KY.',
        'meta_desc': 'Bulk cardboard pickup in Nashville, Middle TN & Southern KY. One-time haul-aways or scheduled pickups for businesses and homes. Free quote: 615-881-2505.',
        'meta_keywords': 'bulk cardboard removal Nashville TN, cardboard removal Clarksville TN, cardboard hauling Bowling Green KY, warehouse recycling Nashville, scheduled cardboard pickups Clarksville, commercial cardboard removal Middle TN, cardboard pickup Nashville, cardboard recycling Middle Tennessee',
        'section1_title': 'Get the Cardboard Out of Your Way',
        'section1_body': [
            'Cardboard piles up fast after a delivery, store reset, office move, or a new home full of boxes. It takes over stockrooms and overflows the dumpster. We pick it up, load it, and take it for recycling whenever it is clean and dry.',
            'You do not have to break the boxes down first, but it can save you money. Pricing is based on the space your load takes up, and flat cardboard takes up much less of it.',
        ],
        'cards_title': 'How Pickup Works',
        'yellow_cards': [
            {'title': '1. Tell Us What You Have', 'body': 'Call or send a photo with a rough idea of the amount and where it is stored.'},
            {'title': '2. Get a Price', 'body': 'We quote by volume, with a $150 minimum for a single pickup.'},
            {'title': '3. We Load and Haul', 'body': 'Our crew does the loading. We schedule around your deliveries, Monday through Friday.'},
            {'title': '4. Set a Schedule', 'body': 'If cardboard is a steady problem, ask about weekly, every-other-week, or monthly pickup.'},
        ],
        'trust_body': 'Call 615-881-2505 to book a one-time cardboard pickup or set up a regular schedule for your business.',
        'local_areas': ['Nashville, TN', 'Hendersonville, TN', 'Gallatin, TN', 'Goodlettsville, TN', 'White House, TN', 'Springfield, TN', 'Portland, TN', 'Franklin, KY'],
        'faqs': [
            {'q': 'Do I need to break down the boxes?', 'a': 'No, but flattened boxes take up less trailer space, and our pricing is based on volume. Breaking them down usually lowers your cost.'},
            {'q': 'Do you pick up pallets and packing material too?', 'a': 'Yes. We can take pallets, foam, and plastic wrap in the same load. Let us know when you call.'},
            {'q': 'Do you offer regular pickups for businesses?', 'a': 'Yes. We can set up weekly, every-other-week, or monthly pickups based on how much cardboard you go through.'},
        ],
    },

    'garage-clean-out': {
        'slug': 'garage-clean-out',
        'title': 'Garage Clean-Out Service',
        'seo_title': 'Garage & Basement Cleanouts in Nashville & Middle TN',
        'hero_h1': 'Garage & Basement Cleanouts in Nashville, Middle TN & Southern KY',
        'hero_sub': 'Park in your garage again. We clear out the boxes, broken tools, and old furniture, and haul it all away.',
        'meta_desc': 'Garage & basement cleanouts in Nashville, Middle TN & Southern KY. We sort, load & haul it all away. Most two-car garages take 2-4 hours. Call 615-881-2505.',
        'meta_keywords': 'garage clean out Nashville TN, garage cleanout Clarksville TN, basement clean out Bowling Green KY, clutter removal Nashville, shelving teardown service Middle TN, organized disposal Clarksville, garage junk removal Nashville, garage cleanout Bowling Green KY',
        'section1_title': 'Take Your Garage Back',
        'section1_body': [
            'Garages and basements collect everything that has no other place to go: holiday bins, old furniture, dead mowers, paint shelves, and boxes from the last move. When it gets to the point that you cannot walk through, we can clear it in a visit.',
            'You choose what stays and what goes. We do the lifting, including workbenches, shelving, freezers, and exercise equipment, and sweep the floor when we are done.',
        ],
        'cards_title': 'How a Garage Cleanout Works',
        'yellow_cards': [
            {'title': '1. Get a Free Estimate', 'body': 'Send photos or have us take a look. Pricing is based on how much trailer space your items fill.'},
            {'title': '2. Pick What Stays', 'body': 'Move or mark the things you are keeping. If it is easier, point as we go.'},
            {'title': '3. We Clear It Out', 'body': 'Our crew carries, loads, and hauls. Shelving and workbenches can be taken down too.'},
            {'title': '4. Swept and Ready', 'body': 'You get a clear floor, and usable items can go to local donation centers.'},
        ],
        'trust_body': 'Most two-car garages take 2 to 4 hours. Call 615-881-2505 or request a quote online, and tell us how full it is.',
        'local_areas': ['Nashville, TN', 'Hendersonville, TN', 'Gallatin, TN', 'Goodlettsville, TN', 'White House, TN', 'Springfield, TN', 'Portland, TN', 'Franklin, KY'],
        'faqs': [
            {'q': 'Can you sort donations from trash?', 'a': "Yes. Tell us what you want to keep, donate, or trash before we start. We'll stage items accordingly and coordinate donation pickups with local charities."},
            {'q': 'Do you take old paint cans, motor oil, or chemicals?', 'a': "We take old paint and used motor oil. If you have leftover latex paint, mix in cat litter and let it dry out before we come. Keep oil-based paint and stain separate and tell us about it. We don't take gasoline, pesticides, herbicides, or pool chemicals. Those go to a household hazardous waste drop-off, which most counties hold during the year. We'll help you identify what qualifies so you can plan ahead."},
            {'q': 'How long does a garage cleanout take?', 'a': 'Most two-car garages: 2–4 hours. Heavily packed garages or those with large items (riding mowers, freezers) can take 4–6 hours. We always quote before starting.'},
        ],
    },

    'storage-unit-clean-out': {
        'slug': 'storage-unit-clean-out',
        'title': 'Storage Unit Clean-Out',
        'seo_title': 'Storage Unit Cleanouts in Nashville & Middle TN',
        'hero_h1': 'Storage Unit Cleanouts in Nashville, Middle TN & Southern KY',
        'hero_sub': 'Stop paying rent on things you do not need. We empty the unit, haul it away, and leave it swept.',
        'meta_desc': 'Storage unit cleanouts in Nashville, Middle TN & Southern KY, typically $150-$475. We empty it, haul it & sweep it. Often same or next day. Call 615-881-2505.',
        'meta_keywords': 'storage unit clean out Nashville TN, storage unit cleanout Clarksville TN, storage unit cleanout Bowling Green KY, delinquent unit clearing Nashville, downsizing storage cleanout Clarksville, off-site junk removal Bowling Green, storage unit junk removal Middle TN, storage facility cleanout Middle Tennessee',
        'section1_title': 'Empty the Unit and End the Monthly Bill',
        'section1_body': [
            "Storage units are easy to fill and hard to empty. Whether you are done paying for one, settling a family member's belongings, or moving and out of time, we load everything out in one visit.",
            'Most units take 1 to 3 hours. Many customers unlock the unit, show us what to keep, and let us handle the rest.',
        ],
        'cards_title': 'What We Clear From Storage Units',
        'yellow_cards': [
            {'title': 'Furniture and Mattresses', 'body': 'Couches, beds, dressers, tables, and the heavy pieces at the very back.'},
            {'title': 'Boxes and Household Goods', 'body': 'Clothes, books, kitchenware, decorations, and bins you have not opened in years.'},
            {'title': 'Appliances, Tools, and Equipment', 'body': 'Washers, dryers, shop tools, exercise machines, and office furniture.'},
            {'title': 'Abandoned Units', 'body': 'Facility owners and managers: once the lien process is complete, we clear the unit so you can rent it again.'},
        ],
        'trust_body': 'Tell us the unit size and how full it is, and we can usually give you a price over the phone. Call 615-881-2505.',
        'local_areas': ['Nashville, TN', 'Hendersonville, TN', 'Gallatin, TN', 'Goodlettsville, TN', 'White House, TN', 'Springfield, TN', 'Portland, TN', 'Franklin, KY'],
        'faqs': [
            {'q': 'How much does a storage unit cleanout cost?', 'a': "Storage unit cleanouts typically run $150–$475 depending on how full the unit is and what's inside. We price by volume — the more truck space your items take up, the higher the cost. We can give you a firm quote over the phone if you describe the unit size and how full it is."},
            {'q': 'Do I need to be at the storage facility during the cleanout?', 'a': "You need to be there to unlock the unit at the start, but you don't have to stay for the duration. Many clients hand us the key and come back when we're done. We'll call you when the unit is cleared and ready for your final walkthrough."},
            {'q': 'Can you clean out a delinquent or abandoned storage unit?', 'a': 'Yes. We work with storage facility owners and managers to clear delinquent units after the lien process is complete. We handle removal, disposal, and leave the unit swept clean and ready to re-rent. Contact us to discuss recurring contracts for facilities with multiple units.'},
            {'q': "What items can't you remove from a storage unit?", 'a': "We cannot remove propane tanks, gasoline, pesticides, pool chemicals, or asbestos. If you're unsure about an item, call us ahead of time — we can usually advise over the phone and in many cases coordinate with the right disposal vendor."},
            {'q': 'How quickly can you clear a storage unit?', 'a': 'Most single storage units are cleared in 1–3 hours. We offer same-day and next-day scheduling in most parts of our service area — Nashville, Clarksville, and Bowling Green — so you can stop paying monthly rent on a unit you no longer need as quickly as possible.'},
        ],
    },

    'hot-tub-removal': {
        'slug': 'hot-tub-removal',
        'title': 'Hot Tub Removal',
        'seo_title': 'Hot Tub Removal in Nashville & Middle TN | $350-$600',
        'hero_h1': 'Hot Tub Removal in Nashville, Middle TN & Southern KY',
        'hero_sub': 'We drain it, cut it up, and haul it away. Most hot tub removals run $350 to $600.',
        'meta_desc': 'Hot tub removal in Nashville, Middle TN & Southern KY. We drain, cut up & haul away old hot tubs and spas. Most jobs $350-$600. Free estimate: 615-881-2505.',
        'meta_keywords': 'hot tub removal Nashville TN, hot tub removal Clarksville TN, hot tub removal Bowling Green KY, safe electrical disconnect spa removal Nashville, spa teardown Clarksville, deck-mounted hot tub removal Bowling Green, jacuzzi removal Nashville, hot tub disposal Middle Tennessee',
        'section1_title': 'Get That Old Hot Tub Out of the Yard',
        'section1_body': [
            'A dead hot tub weighs hundreds of pounds, will not fit through most gates, and is not something trash pickup will take. We cut it into sections where it sits and carry the pieces out, so there is usually no need for a crane.',
            'We remove hot tubs from patios, decks, back yards, and enclosures. If the deck, steps, or gazebo around it needs to go too, our <a href="/light-demolition/" style="color:var(--yellow-dark);font-weight:600;">demolition crew</a> can take care of it in the same visit.',
        ],
        'cards_title': 'How Hot Tub Removal Works',
        'yellow_cards': [
            {'title': '1. Send a Photo', 'body': 'Show us the tub and the path to it. Size, access, and location are what set your estimate.'},
            {'title': '2. Power Off First', 'body': 'The electrical connection has to be disconnected before we arrive. Use a licensed electrician if it is hardwired.'},
            {'title': '3. Drain and Cut', 'body': 'We drain the tub and cut the shell and frame into pieces that fit through a gate.'},
            {'title': '4. Haul and Clean Up', 'body': 'Everything is loaded and hauled off, and we pick up the scraps around the area.'},
        ],
        'trust_body': 'Send a photo of your hot tub or call 615-881-2505 for a free estimate.',
        'local_areas': ['Nashville, TN', 'Hendersonville, TN', 'Gallatin, TN', 'Goodlettsville, TN', 'White House, TN', 'Springfield, TN', 'Portland, TN', 'Franklin, KY'],
        'faqs': [
            {'q': 'Do I need to disconnect the electrical before you arrive?', 'a': "Yes — the electrical connection must be disconnected by a licensed electrician (or at the breaker) before we arrive. We don't perform electrical work. Most electricians can cap off a hot tub circuit in under an hour."},
            {'q': 'How do you get a hot tub out?', 'a': 'We disassemble the hot tub on-site using reciprocating saws and hand tools, breaking it into sections that fit through standard gates and doorways. No cranes needed in most cases.'},
            {'q': 'What does hot tub removal cost?', 'a': 'Most standard hot tub removals run $350–$600. Size, access, and how far we have to carry it all matter. Swim spas, concrete pads, gazebos, and decking can also be removed and may cost more. Send photos for an estimate, and we give you the quote on-site.'},
            {'q': 'What access do you need?', 'a': 'A standard 36" gate opening is ideal. Narrower access means more disassembly time, which affects price. If it\'s on a second-story deck, call us — we\'ve done it, but we need to assess first.'},
        ],
    },

    'move-in-move-out-cleaning': {
        'slug': 'move-in-move-out-cleaning',
        'title': 'Move In/Move Out Cleaning',
        'seo_title': 'Move-In & Move-Out Cleaning in Nashville & Middle TN',
        'hero_h1': 'Move-In & Move-Out Cleaning in Nashville, Middle TN & Southern KY',
        'hero_sub': 'Empty-home cleaning for renters, homeowners, landlords, and property managers. We can haul off what was left behind too.',
        'meta_desc': 'Move-in & move-out cleaning in Nashville, Middle TN & Southern KY. Kitchens, baths, floors & baseboards, plus junk haul-away. Free quote: 615-881-2505.',
        'meta_keywords': 'move in move out cleaning Nashville TN, vacancy cleaning Nashville Tennessee, move out cleaning service Nashville, move in cleaning White House TN, rental property cleaning Nashville Davidson County',
        'section1_title': 'A Clean Start for the Next Person Through the Door',
        'section1_body': [
            'An empty home shows everything: grease behind the stove, dust on the baseboards, and marks where the furniture used to be. We clean the places that get missed when people are busy packing.',
            'Because we are also a junk removal company, you do not need two crews. If a tenant left furniture or trash, we can haul it away and then clean. This is a one-time cleaning for homes between occupants. We do not offer weekly or recurring house cleaning.',
        ],
        'cards_title': 'What We Clean',
        'yellow_cards': [
            {'title': 'Kitchen', 'body': 'Counters, sink, cabinets, and inside the oven and refrigerator, plus behind the stove and refrigerator when they can be moved.'},
            {'title': 'Bathrooms', 'body': 'Tubs, showers, tile, toilets, sinks, vanities, and mirrors.'},
            {'title': 'Floors', 'body': 'Carpets vacuumed, and tile, vinyl, and hardwood swept and mopped.'},
            {'title': 'Walls and Trim', 'body': 'Every major room from ceiling to floor, including baseboards, doors, light switches, and interior windows.'},
            {'title': 'Closets and Laundry', 'body': 'Shelves, closet floors, and the space around the washer and dryer.'},
            {'title': 'Leftover Junk', 'body': 'Furniture, bags, and boxes hauled away before we clean, priced by volume.'},
        ],
        'trust_body': 'Tell us the size of the home, its condition, and your move date. Call 615-881-2505 for a free quote.',
        'local_areas': ['Nashville, TN', 'Hendersonville, TN', 'Gallatin, TN', 'Goodlettsville, TN', 'White House, TN', 'Springfield, TN', 'Portland, TN', 'Franklin, KY', 'Davidson County, TN', 'Robertson County, TN', 'Williamson County, TN', 'Sumner County, TN', 'Wilson County, TN'],
        'faqs': [
            {'q': 'Does the home need to be empty?', 'a': 'It works best that way. If items were left behind, we can haul them away first and then clean.'},
            {'q': 'Do you offer weekly or recurring house cleaning?', 'a': 'No. We clean homes between occupants, before a move-in or after a move-out.'},
            {'q': 'Can you remove carpet stains or odors?', 'a': 'We vacuum carpets, but heavy stains and pet damage may not come out. If the carpet needs to go, we can tear it out and haul it away.'},
            {'q': 'How much does move-out cleaning cost?', 'a': 'It depends on the size and condition of the home. Send photos or call 615-881-2505 for a free estimate.'},
        ],
    },

    'biohazard-cleanup': {
        'slug': 'biohazard-cleanup',
        'title': 'Biohazard & Animal Waste Cleanup',
        'seo_title': 'Biohazard & Animal Waste Cleanup in Nashville & Middle TN',
        'hero_h1': 'Biohazard & Animal Waste Cleanup in Nashville, Middle TN & Southern KY',
        'hero_sub': 'We remove the waste, tear out ruined flooring, and deep clean and sanitize what is left.',
        'meta_desc': 'Biohazard & animal waste cleanup in Nashville, Middle TN & Southern KY. Feces, urine-soaked floors, junk removal & sanitizing. Call 615-881-2505.',
        'meta_keywords': 'biohazard cleanup Nashville TN, animal waste cleanup Middle Tennessee, dog urine floor removal Nashville, pet feces cleanup rental property, sanitizing cleaning Sumner County',
        'section1_title': 'When a House Needs More Than a Regular Cleaning',
        'section1_body': [
            'Some homes are past the point where a mop and a dumpster will fix them. Animal waste has soaked into the floors, the furniture is ruined, and the smell hits you at the door. Most cleaning companies will not take that on, and most junk haulers stop once the furniture is out.',
            'We do all of it: haul away what is contaminated, pull up the flooring that cannot be saved, and deep clean and sanitize the rest. You deal with one company instead of three.',
        ],
        'cards_title': 'What We Take Care Of',
        'yellow_cards': [
            {'title': 'Animal Feces and Urine', 'body': 'Waste removed from floors, carpet, yards, garages, and crates.'},
            {'title': 'Ruined Flooring', 'body': 'Carpet, padding, vinyl, laminate, and hardwood torn out and hauled away.'},
            {'title': 'Contaminated Belongings', 'body': 'Mattresses, couches, rugs, and trash, including bed bug items.'},
            {'title': 'Deep Cleaning and Sanitizing', 'body': 'Kitchens, bathrooms, walls, trim, and the floors that can be kept.'},
        ],
        'trust_body': 'Send photos or call 615-881-2505. Tell us what happened and which rooms are affected, and we will set up a private walk-through.',
        'local_areas': ['Nashville, TN', 'Hendersonville, TN', 'Gallatin, TN', 'Goodlettsville, TN', 'White House, TN', 'Springfield, TN', 'Portland, TN', 'Franklin, KY', 'Orlinda, TN'],
        'faqs': [],
    },

    'estate-hoarder-cleanout': {
        'slug': 'estate-hoarder-cleanout',
        'title': 'Estate & Hoarder Home Cleanouts',
        'seo_title': 'Hoarder House Cleanouts in Nashville & Middle TN',
        'hero_h1': 'Hoarder & Estate Home Cleanouts in Nashville, Middle TN & Southern KY',
        'hero_sub': 'Patient, private help for homes that have become too full to handle alone. No judgment, and a free in-person walk-through.',
        'meta_desc': 'Hoarder house & estate cleanouts in Nashville, Middle TN & Southern KY. Private, no-judgment help and a free in-person walk-through. Call 615-881-2505.',
        'meta_keywords': 'probate cleanout Nashville TN, hoarding help Clarksville TN, estate liquidation assistance Bowling Green, hoarder home cleanup Middle Tennessee, estate cleanout Southern KY, senior downsizing Nashville, probate junk removal Robertson County',
        'section1_title': 'Help Without Judgment',
        'section1_body': [
            "It is hard to ask for help with a home that has gotten out of control, whether it is yours, a parent's, or one you inherited. We have cleared rooms packed wall to wall, and we treat the people involved with respect.",
            'You set the pace. We can work through the home one room at a time, checking with you as we go, or clear it all at once if you are on a deadline. Before we start, tell us what to watch for, such as documents, jewelry, photos, or cash, and we will set it aside.',
        ],
        'cards_title': 'Who We Help',
        'yellow_cards': [
            {'title': 'Families of Someone Who Hoards', 'body': "We help you make the home safe to live in again, and work with your loved one's wishes where we can."},
            {'title': 'Heirs and Executors', 'body': 'Inherited a very full house? We clear it so it can be cleaned, repaired, or sold, and can provide photos for your records.'},
            {'title': 'Seniors Downsizing', 'body': 'When a parent is moving to a smaller place, we remove what is not going along.'},
            {'title': 'Realtors and Buyers', 'body': 'We empty homes that were sold as-is, so inspections and repairs can begin.'},
        ],
        'section2_title': 'What to Know Before We Start',
        'section2_body': [
            'These cleanouts are priced by a free in-person walk-through, because no two homes are alike. They can easily reach 40 to 60 or more cubic yards and can run $2,000 or more. You get the price before work begins.',
            'We handle homes with animal waste, urine damage, roaches, and bed bugs. We haul, tear out ruined flooring, and then deep clean and sanitize. That work costs more than a standard cleanout, and we include it in your quote.',
        ],
        'trust_body': 'Call 615-881-2505 and tell us what is going on. We will set up a private walk-through at a time that works for you.',
        'local_areas': ['Nashville, TN', 'Hendersonville, TN', 'Gallatin, TN', 'Goodlettsville, TN', 'White House, TN', 'Springfield, TN', 'Portland, TN', 'Franklin, KY', 'Orlinda, TN'],
        'faqs': [
            {'q': 'How much does a hoarder home cleanout cost?', 'a': 'Hoarder home cleanouts are priced by a free in-person walk-through. They can easily be 40–60+ cubic yards and can run $2,000 or more, depending on the size of the home and the severity of accumulation. You get your price before any work begins, so there are no surprises.'},
            {'q': 'Do you work with probate attorneys and real estate agents?', 'a': 'Yes. We regularly coordinate with executors, probate attorneys, and listing agents to meet court-ordered or market-deadline timelines. We can provide written confirmation of removal and before/after photos for legal documentation upon request.'},
            {'q': 'Do I need to be present during the cleanout?', 'a': 'Not necessarily. Many of our clients — especially those managing an estate from out of state — authorize a trusted family member or attorney to be present in their place. We communicate clearly before, during, and after the job so you always know what was removed.'},
            {'q': 'What happens to the items you remove?', 'a': 'We sort everything into donate, recycle, and dispose categories. Usable furniture and household goods go to local donation centers. Metals and electronics are recycled. Only items that cannot be reused or recycled go to the landfill. We aim to keep as much out of the landfill as possible.'},
            {'q': 'How long does an estate or hoarder cleanout take?', 'a': "A single-room or small-unit cleanout can be done in a few hours. A full hoarder home — especially a multi-bedroom house with years of accumulation — typically takes one to three days. We'll give you a realistic timeline estimate during your free on-site quote."},
        ],
    },

    'property-manager-hub': {
        'slug': 'property-manager-hub',
        'title': 'Property Manager Cleanout Services',
        'seo_title': 'Property Management Cleanouts in Nashville & Middle TN',
        'hero_h1': 'Cleanout Services for Property Managers in Middle TN & Southern KY',
        'hero_sub': 'One vendor for evictions, trash-outs, tear-outs, and move-out cleaning. One call, one crew, one invoice.',
        'meta_desc': 'Cleanouts for property managers in Nashville, Middle TN & Southern KY. Evictions, REO trash-outs, dumpster areas, demo & cleaning. Call 615-881-2505.',
        'meta_keywords': 'eviction cleanout Nashville TN, foreclosure trash-out Clarksville TN, property management junk removal Bowling Green, REO property cleanout Middle Tennessee, landlord junk removal Nashville, eviction debris removal Southern KY, property manager cleanout service',
        'section1_title': 'Turn Units Faster With One Vendor',
        'section1_body': [
            'A vacant unit can need three or four different contractors before it is rentable. We cover hauling, demolition, and move-out cleaning with our own crew, so there is less to schedule and fewer people to chase.',
            'We work with property managers, landlords, REO agents, and commercial property owners. You get a price before work starts, photos when it is finished, and an invoice sent to your office.',
        ],
        'cards_title': 'What We Do for Property Managers',
        'yellow_cards': [
            {'title': 'Eviction and Move-Out Cleanouts', 'body': 'Furniture, trash, and belongings cleared from the unit, garage, and yard. <a href="/eviction-clean-out/">More on evictions</a>.'},
            {'title': 'Foreclosure and REO Trash-Outs', 'body': 'Bank-owned homes emptied and photographed for your file. <a href="/foreclosure-clean-out/">More on foreclosures</a>.'},
            {'title': 'Dumpster Areas and Illegal Dumping', 'body': 'Overflow around dumpsters, dumped furniture, and trash along fence lines, ditches, and wooded edges.'},
            {'title': 'Tear-Outs', 'body': 'Damaged flooring, cabinets, bathrooms, and drywall removed before your contractor starts. <a href="/light-demolition/">More on demolition</a>.'},
            {'title': 'Move-Out Cleaning', 'body': 'Kitchens, bathrooms, and floors cleaned once the unit is empty. <a href="/move-in-move-out-cleaning/">More on cleaning</a>.'},
            {'title': 'Sheds and Fences', 'body': 'Falling-down sheds, broken fences, and old decks taken down and hauled away. <a href="/fence-removal/">More on fence removal</a>.'},
        ],
        'trust_body': 'Have a unit that needs clearing, or want us on your vendor list? Call 615-881-2505.',
        'local_areas': ['Nashville, TN', 'Hendersonville, TN', 'Gallatin, TN', 'Goodlettsville, TN', 'White House, TN', 'Springfield, TN', 'Portland, TN', 'Franklin, KY', 'Orlinda, TN'],
        'faqs': [
            {'q': 'How fast can you get to a unit?', 'a': 'Same-day and next-day service is often available. Call 615-881-2505 with the address and your deadline.'},
            {'q': 'Can you invoice our management company?', 'a': 'Yes. We can invoice the company directly and arrange access with your on-site staff.'},
            {'q': 'Do you provide before and after photos?', 'a': 'Yes. Photos are standard on foreclosure and REO jobs, and available on request for everything else.'},
            {'q': 'Do you handle hazardous or biohazard cleanup?', 'a': 'We handle biohazard cleanup such as animal feces and urine, including floor removal, deep cleaning, and sanitizing. We also remove bed bug furniture and mattresses. We also handle blood, sewage, and needles. All of these cost more than a standard cleanout. We do not remove mold, asbestos, or chemicals.'},
        ],
    },

    # Removal for a fee, not buying (Christian, Dec 2026). On large loads a split of the
    # scrap value can be negotiated, paid only after certified scrap yard tickets.
    'scrap-metal-pickup': {
        'slug': 'scrap-metal-pickup',
        'title': 'Scrap Metal Removal',
        'seo_title': 'Scrap Metal Removal & Pickup in Middle TN',
        'hero_h1': 'Scrap Metal Removal in Middle TN & Southern KY',
        'hero_sub': 'Old appliances, metal furniture, pipe, siding, and shop scrap loaded and hauled away from your home or business.',
        'meta_desc': 'Scrap metal removal in Middle TN & Southern KY. Appliances, pipe, siding, shelving & shop scrap loaded and hauled away from $150. Call 615-881-2505.',
        'meta_keywords': 'scrap metal removal Middle Tennessee, scrap metal pickup Gallatin TN, scrap metal haul away Nashville, junk metal pick up, residential scrap metal removal Goodlettsville TN, commercial scrap metal removal, metal shed removal, old appliance haul away',
        'section1_title': 'Get Rid of the Metal Pile',
        'section1_body': [
            'Metal is heavy, sharp, and awkward to move, and most trash trucks will not take it. If you have a pile behind the barn, a shop full of offcuts, or a dead washer in the basement, our crew will carry it out, load it, and haul it away.',
            'This is a paid removal service, priced like our other hauling. You are paying for the labor, the trailer, and the trip, so you do not have to load a truck or wait in line at a scrap yard. We do not buy scrap on the spot, but if you have a large quantity of high-value metal, such as copper or aluminum, ask us about splitting what the scrap yard pays.',
        ],
        'cards_title': 'Metal We Haul Away',
        'yellow_cards': [
            {'title': 'Around the House', 'body': 'Washers, dryers, stoves, water heaters, bed frames, filing cabinets, grills, and exercise equipment.'},
            {'title': 'Yard and Barn', 'body': 'Chain-link, T-posts, wire, roofing tin, swing sets, old mowers, and metal sheds.'},
            {'title': 'Remodeling and Trades', 'body': 'Copper and steel pipe, wiring, ductwork, gutters, aluminum siding, and cast iron tubs.'},
            {'title': 'Shops and Businesses', 'body': 'Shelving, pallet racking, desks, lockers, electric motors, and metal offcuts.'},
        ],
        'trust_body': 'Send us a photo of the pile, or call 615-881-2505 for a free estimate.',
        'local_areas': ['Nashville, TN', 'Hendersonville, TN', 'Gallatin, TN', 'Goodlettsville, TN', 'White House, TN', 'Springfield, TN', 'Portland, TN', 'Franklin, KY', 'Orlinda, TN'],
        'faqs': [
            {'q': 'Do you buy scrap metal?', 'a': 'We do not buy scrap on the spot. We remove it for a fee. For large quantities of high-value metal, such as copper or aluminum, we are open to negotiating a split of the scrap value. Any money back is paid only after the scrap yard gives us certified tickets showing the weight and value.'},
            {'q': 'How much does scrap metal removal cost?', 'a': 'It starts at $150 for up to 2 cubic yards and is prorated by volume, up to $875 for a full 20 cubic yard trailer. A photo is enough for an estimate.'},
        ],
    },

    'light-demolition': {
        'slug': 'light-demolition',
        'title': 'Demolition Services',
        'seo_title': 'Interior & Exterior Demolition in Nashville & Middle TN',
        'hero_h1': 'Interior & Exterior Demolition in Nashville, Middle TN & Southern KY',
        'hero_sub': 'Kitchens, bathrooms, subfloors, sheds, decks, and fences: we tear it out and haul it away across Nashville, Clarksville & Bowling Green.',
        'meta_desc': 'Interior and exterior demolition in Middle TN & Southern KY: kitchens, bathrooms, subfloors, sheds, decks & fences. Haul-away included. Call 615-881-2505.',
        'meta_keywords': 'demolition Nashville TN, interior demolition Nashville TN, kitchen demolition Middle Tennessee, bathroom demolition Nashville, subfloor removal Middle Tennessee, shed demolition Nashville TN, hot tub removal Clarksville TN, fence removal Bowling Green KY, deck teardown Middle Tennessee, demolition Southern KY, shed removal Nashville, structure demolition Robertson County, deck removal Clarksville',
        'section1_title': 'We Tear It Out and Haul It Away',
        'section1_body': [
            'Remodeling a kitchen or bathroom? Pulling up a rotted subfloor? Need an old shed or deck gone? We do the demolition and the hauling, so your contractor or your next project can start with a clear space.',
            'The same crew that tears it down loads it up, which means no separate debris pickup to schedule. We protect the areas that are staying and clean up before we leave.',
        ],
        'cards_title': 'What We Demo & Remove',
        'yellow_cards': [
            {'title': 'Full Kitchen Demolition', 'body': 'Cabinets, countertops, backsplash, flooring, and appliances torn out and hauled away, leaving the room ready for your remodel.'},
            {'title': 'Bathroom Demolition', 'body': 'Tubs, showers, vanities, toilets, tile, and flooring removed and hauled off so your contractor can start on a clear room.'},
            {'title': 'Flooring & Subfloor Removal', 'body': 'We pull up old flooring and damaged or rotted subfloor and haul all of it away, whether it is one room or the whole home.'},
            {'title': 'Shed Demolition & Removal', 'body': 'Wood, metal, and vinyl sheds in any condition. We take the structure down, remove the floor and blocks, and haul everything away.'},
            {'title': 'Deck Teardown & Hauling', 'body': 'Decking, railings, framing, posts, and stairs removed, whether the deck is attached to the house or freestanding.'},
            {'title': 'Fence Removal', 'body': 'Wood, chain-link, metal, and vinyl fences taken down. Posts are pulled, or cut flush if they are set in concrete.'},
            {'title': 'Hot Tub & Spa Removal', 'body': 'We drain the tub, cut it into sections, and load it out. The power needs to be disconnected first, by a licensed electrician if it is hardwired. A deck or enclosure around the tub can go in the same visit.'},
        ],
        'section2_title': 'Other Demolition & Larger Projects',
        'section2_body': [
            "In addition to sheds, decks, fences, and hot tubs, we also handle swing set and playset removal, pergola and gazebo teardown, carport removal, above-ground pool removal, trampoline removal, and small outbuilding demolition. Call 615-881-2505 and describe your project — we'll give you a straight answer and a free estimate.",
            'Planning something bigger, like gutting a whole interior or a full house teardown? We want to hear about it. We will walk the property with you, talk through scope, permits, and utility disconnects, and give you a free estimate.',
        ],
        'trust_body': 'Send photos or call 615-881-2505 for a free demolition estimate. A half day runs about $1,300 and a full day about $2,600, including taxes and fuel.',
        'local_areas': ['Nashville, TN', 'Hendersonville, TN', 'Gallatin, TN', 'Goodlettsville, TN', 'White House, TN', 'Springfield, TN', 'Portland, TN', 'Franklin, KY', 'Orlinda, TN'],
        'faqs': [
            {'q': 'How much does demolition cost?', 'a': 'Demolition is priced by estimate. As a guide, a half day (4 hours) runs about $1,300 and a full day (8 hours) about $2,600, including taxes and fuel. That covers a crew of 3–4 and debris haul-away. We confirm your price with a free estimate before any work starts.'},
            {'q': 'Do you do interior demolition?', 'a': 'Yes. We tear out full kitchens, bathrooms, flooring, and subfloors, and haul away the debris. Tell us about the space and we will set up a free estimate.'},
            {'q': 'Do I need a permit to demolish a shed?', 'a': "In most Tennessee and Kentucky municipalities, sheds under 200 sq ft don't require a demolition permit — but rules vary by county. We recommend confirming with your local codes office. We're not responsible for permit compliance."},
            {'q': 'How long does shed demolition take?', 'a': 'Most residential sheds: 2–4 hours including cleanup and haul-away. Larger structures or those with concrete slabs take longer.'},
            {'q': 'Is there a size limit on what you demo?', 'a': "No hard limit — we've demo'd large outbuildings and small barns. For anything over ~400 sq ft, call us to discuss access, haul volume, and pricing."},
            {'q': 'What happens to the debris?', 'a': 'All wood, metal, and roofing goes to appropriate disposal facilities. Tipping fees for shingle debris are high (e.g., $100/ton at Wilson County Landfill) — we factor this into quotes for shed roofs with shingles.'},
        ],
    },

}

CITY_PAGES = {
    'nashville': {
        'slug': 'junk-removal-nashville',
        'city_name': 'Nashville, TN',
        'region_name': 'Davidson County',
        'meta_title': 'Junk Removal Nashville TN | Junk Busters LLC',
        'meta_desc': 'Junk Busters LLC serves Nashville, TN with fast junk removal, estate cleanouts, eviction cleanouts, move-out cleaning & scrap metal removal. Davidson County specialists. Call 615-881-2505.',
        'meta_keywords': 'junk removal Nashville TN, estate cleanout Nashville, eviction cleanout Davidson County, move out cleaning Nashville, junk hauling Nashville, foreclosure cleanout Nashville TN',
        'hero_h1': 'Junk Removal & Cleanout Services in Nashville, TN',
        'hero_sub': 'Serving all of Davidson County — East Nashville, Bellevue, Antioch, Donelson & beyond. Fully insured. Same-day availability. Call 615-881-2505.',
        'area_served': 'Nashville TN, Davidson County TN, East Nashville, Antioch TN, Donelson TN',
        'intro': [
            'Junk Busters LLC is Nashville\'s dependable junk removal and cleanout company. From single-item pickups in East Nashville to full estate cleanouts in Bellevue, our background-checked crews cover all of Davidson County with upfront pricing and same-day availability.',
            'Nashville\'s booming rental market and constant real estate activity mean landlords, property managers, and homeowners need a reliable hauling partner they can call on short notice. We built our company around exactly that demand — fast scheduling, fair pricing, and crews that show up when they say they will.',
        ],
        'services': [
            {'name': 'Junk Removal', 'desc': 'Full-service haul-away for furniture, appliances, yard debris, and more. Upfront pricing, no hidden fees.', 'slug': 'junk-removal'},
            {'name': 'Estate Clean-Out', 'desc': 'Compassionate full-estate clearing for probate, senior downsizing, and real estate readiness in Davidson County.', 'slug': 'estate-clean-out'},
            {'name': 'Eviction Clean-Out', 'desc': 'Rapid eviction trash-outs for Nashville landlords and property managers. We turn units fast.', 'slug': 'eviction-clean-out'},
            {'name': 'Foreclosure Clean-Out', 'desc': 'Get Nashville foreclosed and REO properties market-ready fast. Full-service cleanouts.', 'slug': 'foreclosure-clean-out'},
            {'name': 'Move-Out Deep Cleaning', 'desc': 'Security-deposit-ready move-out cleaning for Nashville apartments and rental homes.', 'slug': 'move-in-move-out-cleaning'},
            {'name': 'Garage Clean-Out', 'desc': 'Reclaim your Nashville garage — we sort, haul, and dispose responsibly.', 'slug': 'garage-clean-out'},
            {'name': 'Hot Tub Removal', 'desc': 'Safe hot tub disassembly and removal anywhere in Davidson County.', 'slug': 'hot-tub-removal'},
            {'name': 'Scrap Metal Removal', 'desc': 'Old appliances, pipe, siding, and shop scrap loaded and hauled away in Nashville.', 'slug': 'scrap-metal-pickup'},
        ],
        'trust_body': 'Junk Busters LLC has served hundreds of Nashville homeowners, landlords, and property managers with fast turnarounds and upfront pricing. We are locally owned, fully insured, and committed to leaving your space clutter-free. Call 615-881-2505 today for a free estimate.',
        'local_areas': ['Nashville, TN', 'East Nashville, TN', 'Antioch, TN', 'Donelson, TN', 'Bellevue, TN', 'Hermitage, TN', 'Madison, TN', 'Berry Hill, TN', 'Old Hickory, TN', 'Hendersonville, TN', 'Gallatin, TN', 'Goodlettsville, TN', 'White House, TN', 'Springfield, TN', 'Portland, TN', 'Franklin, KY'],
        'disposal_note': 'Your price already includes landfill fees. Heavy construction debris costs more because Davidson County has no commercial landfill open to independent haulers, so we take it to nearby counties.',
    },
    'white-house': {
        'slug': 'junk-removal-white-house-tn',
        'city_name': 'White House, TN',
        'region_name': 'Robertson and Sumner Counties',
        'meta_title': 'Junk Removal White House TN | Junk Busters LLC',
        'meta_desc': 'Junk Busters LLC serves White House, TN with junk removal, estate cleanouts, eviction cleanouts & more. Robertson & Sumner County specialists. Call 615-881-2505.',
        'meta_keywords': 'junk removal White House TN, estate cleanout White House, eviction cleanout Robertson County, junk hauling Sumner County TN, cleanout services White House Tennessee',
        'hero_h1': 'Junk Removal & Cleanout Services in White House, TN',
        'hero_sub': 'Serving White House, Greenbrier, Millersville & all of Robertson and Sumner County. Background-checked crews. Call 615-881-2505.',
        'area_served': 'White House TN, Robertson County TN, Sumner County TN, Greenbrier TN',
        'intro': [
            'Junk Busters LLC is headquartered in Orlinda, TN — making White House one of our closest and most frequently served communities. We know the roads, the neighborhoods, and the people here, and we take pride in delivering fast, reliable junk removal and cleanout services to Robertson and Sumner County residents.',
            'Whether you need a quick furniture pickup, a full garage cleanout, or an estate cleared after a loss, our team is ready to help. No long wait times, no hidden fees — just honest work done right.',
        ],
        'services': [
            {'name': 'Junk Removal', 'desc': 'Fast furniture, appliance, and debris haul-away for White House homes and businesses.', 'slug': 'junk-removal'},
            {'name': 'Estate Clean-Out', 'desc': 'Compassionate full-estate clearing for Robertson and Sumner County families.', 'slug': 'estate-clean-out'},
            {'name': 'Garage Clean-Out', 'desc': 'Reclaim your garage — we haul away everything you no longer need.', 'slug': 'garage-clean-out'},
            {'name': 'Eviction Clean-Out', 'desc': 'Fast eviction trash-outs for White House landlords and property managers.', 'slug': 'eviction-clean-out'},
            {'name': 'Hot Tub Removal', 'desc': 'Safe hot tub disassembly and removal in White House and surrounding areas.', 'slug': 'hot-tub-removal'},
            {'name': 'Move-Out Deep Cleaning', 'desc': 'Security-deposit-ready move-out cleaning for White House rental properties.', 'slug': 'move-in-move-out-cleaning'},
            {'name': 'Demolition', 'desc': 'Kitchen, bathroom, and subfloor tear-outs, plus shed teardown, deck removal, fence demo — we knock it down and haul it away.', 'slug': 'light-demolition'},
            {'name': 'Scrap Metal Removal', 'desc': 'Old appliances, pipe, siding, and shop scrap loaded and hauled away in the White House area.', 'slug': 'scrap-metal-pickup'},
        ],
        'trust_body': 'As a Robertson County-based company, Junk Busters LLC is your local junk removal expert in White House, TN. We offer same-day and next-day service, upfront pricing, and a crew that treats your property with respect. Call 615-881-2505 for a free estimate.',
        'local_areas': ['White House, TN', 'Greenbrier, TN', 'Millersville, TN', 'Orlinda, TN', 'Cottontown, TN', 'Cedar Hill, TN', 'Ridgetop, TN', 'Bethpage, TN', 'Nashville, TN', 'Hendersonville, TN', 'Gallatin, TN', 'Goodlettsville, TN', 'Springfield, TN', 'Portland, TN', 'Franklin, KY'],
        'disposal_note': 'Your price already includes landfill fees, and Robertson and Sumner County customers get 10% off load prices.',
    },
    'hendersonville': {
        'slug': 'junk-removal-hendersonville-tn',
        'city_name': 'Hendersonville, TN',
        'region_name': 'Sumner County',
        'meta_title': 'Junk Removal Hendersonville TN | Junk Busters LLC',
        'meta_desc': 'Junk Busters LLC serves Hendersonville, TN with junk removal, estate cleanouts, garage cleanouts & more. Sumner County specialists. Call 615-881-2505.',
        'meta_keywords': 'junk removal Hendersonville TN, estate cleanout Hendersonville, garage cleanout Sumner County, junk hauling Hendersonville Tennessee, cleanout services Hendersonville TN',
        'hero_h1': 'Junk Removal & Cleanout Services in Hendersonville, TN',
        'hero_sub': 'Serving Hendersonville, Gallatin, Goodlettsville & all of Sumner County. Background-checked and insured. Call 615-881-2505.',
        'area_served': 'Hendersonville TN, Sumner County TN, Gallatin TN, Goodlettsville TN',
        'intro': [
            'Junk Busters LLC serves Hendersonville and all of Sumner County with professional junk removal, estate cleanouts, and property cleanup services. Our crews are background-checked, fully insured, and ready to handle everything from single-item pickups to complete property cleanouts.',
            'Hendersonville\'s growing residential community and active real estate market mean we\'re regularly helping homeowners, landlords, and real estate agents clear properties quickly and cleanly. Call us and we\'ll have a crew out to you fast.',
        ],
        'services': [
            {'name': 'Junk Removal', 'desc': 'Full-service haul-away for Hendersonville homes and rental properties.', 'slug': 'junk-removal'},
            {'name': 'Estate Clean-Out', 'desc': 'Thorough and compassionate estate clearing for Sumner County families.', 'slug': 'estate-clean-out'},
            {'name': 'Garage Clean-Out', 'desc': 'Reclaim your Hendersonville garage — we remove everything you no longer need.', 'slug': 'garage-clean-out'},
            {'name': 'Eviction Clean-Out', 'desc': 'Fast turnaround eviction cleanouts for Hendersonville landlords.', 'slug': 'eviction-clean-out'},
            {'name': 'Hot Tub Removal', 'desc': 'Safe hot tub and spa removal in Hendersonville and Sumner County.', 'slug': 'hot-tub-removal'},
            {'name': 'Move-Out Cleaning', 'desc': 'Security-deposit-ready cleaning for Hendersonville rental properties.', 'slug': 'move-in-move-out-cleaning'},
            {'name': 'Foreclosure Clean-Out', 'desc': 'Get Hendersonville REO properties market-ready fast.', 'slug': 'foreclosure-clean-out'},
            {'name': 'Scrap Metal Removal', 'desc': 'Old appliances, pipe, siding, and shop scrap loaded and hauled away in the Hendersonville area.', 'slug': 'scrap-metal-pickup'},
        ],
        'trust_body': 'Junk Busters LLC brings dependable, upfront-priced junk removal and cleanout services to Hendersonville and all of Sumner County. Locally owned, fully insured, and always on time. Call 615-881-2505 for a free estimate.',
        'local_areas': ['Hendersonville, TN', 'Westmoreland, TN', 'Bethpage, TN', 'Cottontown, TN', 'Madison, TN', 'Old Hickory, TN', 'Ridgetop, TN', 'Millersville, TN', 'Nashville, TN', 'Gallatin, TN', 'Goodlettsville, TN', 'White House, TN', 'Springfield, TN', 'Portland, TN', 'Franklin, KY'],
        'disposal_note': 'Your price already includes landfill fees. Mattresses and box springs are $50 each when added to a load. Sumner County customers also get 10% off load prices.',
    },
    'gallatin': {
        'slug': 'junk-removal-gallatin-tn',
        'city_name': 'Gallatin, TN',
        'region_name': 'Sumner County',
        'meta_title': 'Junk Removal Gallatin TN | Junk Busters LLC',
        'meta_desc': 'Junk Busters LLC serves Gallatin, TN with junk removal, estate cleanouts, eviction cleanouts & more. Sumner County specialists. Call 615-881-2505.',
        'meta_keywords': 'junk removal Gallatin TN, estate cleanout Gallatin, eviction cleanout Sumner County, junk hauling Gallatin Tennessee, cleanout services Gallatin TN',
        'hero_h1': 'Junk Removal & Cleanout Services in Gallatin, TN',
        'hero_sub': 'Serving Gallatin, Hendersonville, Portland & all of Sumner County. Upfront pricing, fully insured. Call 615-881-2505.',
        'area_served': 'Gallatin TN, Sumner County TN, Hendersonville TN, Portland TN',
        'intro': [
            'Junk Busters LLC serves Gallatin and all of Sumner County with reliable, affordable junk removal and cleanout services. As the county seat, Gallatin has a mix of historic properties, growing neighborhoods, and active rental markets — all of which create regular demand for fast, professional cleanout crews.',
            'Our background-checked team handles everything from single-item furniture removal to complete estate cleanouts. We arrive on time, work efficiently, and haul everything away so you don\'t have to make a single dump run.',
        ],
        'services': [
            {'name': 'Junk Removal', 'desc': 'Full-service haul-away for Gallatin homes, rentals, and businesses.', 'slug': 'junk-removal'},
            {'name': 'Estate Clean-Out', 'desc': 'Compassionate estate clearing for Sumner County families and real estate agents.', 'slug': 'estate-clean-out'},
            {'name': 'Eviction Clean-Out', 'desc': 'Fast eviction trash-outs for Gallatin landlords and property managers.', 'slug': 'eviction-clean-out'},
            {'name': 'Garage Clean-Out', 'desc': 'Reclaim your Gallatin garage — we haul everything you no longer need.', 'slug': 'garage-clean-out'},
            {'name': 'Hot Tub Removal', 'desc': 'Safe hot tub and spa removal in Gallatin and Sumner County.', 'slug': 'hot-tub-removal'},
            {'name': 'Foreclosure Clean-Out', 'desc': 'Get Gallatin REO properties market-ready fast.', 'slug': 'foreclosure-clean-out'},
            {'name': 'Move-Out Cleaning', 'desc': 'Security-deposit-ready cleaning for Gallatin rental properties.', 'slug': 'move-in-move-out-cleaning'},
            {'name': 'Scrap Metal Removal', 'desc': 'Old appliances, pipe, siding, and shop scrap loaded and hauled away in the Gallatin area.', 'slug': 'scrap-metal-pickup'},
        ],
        'trust_body': 'Junk Busters LLC is your dependable junk removal partner in Gallatin, TN. We offer same-day and next-day scheduling, upfront volume-based pricing, and crews that treat your property with care. Call 615-881-2505 for a free estimate today.',
        'local_areas': ['Gallatin, TN', 'Westmoreland, TN', 'Bethpage, TN', 'Cottontown, TN', 'Millersville, TN', 'Mitchellville, TN', 'Old Hickory, TN', 'Nashville, TN', 'Hendersonville, TN', 'Goodlettsville, TN', 'White House, TN', 'Springfield, TN', 'Portland, TN', 'Franklin, KY'],
        'disposal_note': 'Your price already includes landfill fees. Mattresses and box springs are $50 each when added to a load. Sumner County customers also get 10% off load prices.',
    },
    'springfield': {
        'slug': 'junk-removal-springfield-tn',
        'city_name': 'Springfield, TN',
        'region_name': 'Robertson County',
        'meta_title': 'Junk Removal Springfield TN | Junk Busters LLC',
        'meta_desc': 'Junk Busters LLC serves Springfield, TN with junk removal, estate cleanouts, eviction cleanouts & more. Robertson County specialists. Call 615-881-2505.',
        'meta_keywords': 'junk removal Springfield TN, estate cleanout Springfield, eviction cleanout Robertson County, junk hauling Springfield Tennessee, cleanout services Robertson County TN',
        'hero_h1': 'Junk Removal & Cleanout Services in Springfield, TN',
        'hero_sub': 'Serving Springfield, White House, Greenbrier & all of Robertson County. Background-checked crews. Call 615-881-2505.',
        'area_served': 'Springfield TN, Robertson County TN, White House TN, Greenbrier TN',
        'intro': [
            'Junk Busters LLC serves Springfield and Robertson County with fast, professional junk removal and property cleanout services. Based in nearby Orlinda, we\'re one of the closest hauling companies to Springfield — which means faster response times and lower costs for our Robertson County customers.',
            'From clearing out old farm equipment to estate cleanouts and rental property turnovers, our crew handles jobs of all sizes with the same level of care and professionalism. Call us today and we\'ll have an estimate to you quickly.',
        ],
        'services': [
            {'name': 'Junk Removal', 'desc': 'Full-service haul-away for Springfield homes, farms, and businesses.', 'slug': 'junk-removal'},
            {'name': 'Estate Clean-Out', 'desc': 'Compassionate estate clearing for Robertson County families.', 'slug': 'estate-clean-out'},
            {'name': 'Eviction Clean-Out', 'desc': 'Fast eviction trash-outs for Springfield landlords and property managers.', 'slug': 'eviction-clean-out'},
            {'name': 'Garage Clean-Out', 'desc': 'Reclaim your garage or outbuilding — we haul everything away.', 'slug': 'garage-clean-out'},
            {'name': 'Demolition', 'desc': 'Kitchen, bathroom, and subfloor tear-outs, plus shed teardown, fence removal, and deck demolition in Robertson County.', 'slug': 'light-demolition'},
            {'name': 'Hot Tub Removal', 'desc': 'Safe hot tub and spa removal in Springfield and surrounding areas.', 'slug': 'hot-tub-removal'},
            {'name': 'Foreclosure Clean-Out', 'desc': 'Get Robertson County REO and bank-owned properties market-ready.', 'slug': 'foreclosure-clean-out'},
            {'name': 'Scrap Metal Removal', 'desc': 'Old appliances, pipe, siding, and shop scrap loaded and hauled away in the Springfield area.', 'slug': 'scrap-metal-pickup'},
        ],
        'trust_body': 'Junk Busters LLC is Robertson County\'s local junk removal and cleanout company. Headquartered in Orlinda, we\'re just minutes from Springfield and ready to serve. Upfront pricing, no hidden fees, and crews that show up when they say they will. Call 615-881-2505 today.',
        'local_areas': ['Springfield, TN', 'Greenbrier, TN', 'Orlinda, TN', 'Cedar Hill, TN', 'Coopertown, TN', 'Adams, TN', 'Ridgetop, TN', 'Millersville, TN', 'Cottontown, TN', 'Nashville, TN', 'Hendersonville, TN', 'Gallatin, TN', 'Goodlettsville, TN', 'White House, TN', 'Portland, TN', 'Franklin, KY'],
        'disposal_note': 'Your price already includes landfill fees, and Robertson County customers get 10% off load prices.',
    },
    'goodlettsville': {
        'slug': 'junk-removal-goodlettsville-tn',
        'city_name': 'Goodlettsville, TN',
        'region_name': 'northern Davidson and Sumner Counties',
        'meta_title': 'Junk Removal Goodlettsville TN | Junk Busters LLC',
        'meta_desc': 'Junk Busters LLC serves Goodlettsville, TN with junk removal, estate cleanouts, garage cleanouts & more. Davidson & Sumner County border community. Call 615-881-2505.',
        'meta_keywords': 'junk removal Goodlettsville TN, estate cleanout Goodlettsville, garage cleanout Goodlettsville, junk hauling Goodlettsville Tennessee',
        'hero_h1': 'Junk Removal & Cleanout Services in Goodlettsville, TN',
        'hero_sub': 'Serving Goodlettsville, Millersville, Greenbrier & the Davidson-Sumner County border area. Fully insured. Call 615-881-2505.',
        'area_served': 'Goodlettsville TN, Davidson County TN, Sumner County TN, Millersville TN',
        'intro': [
            'Junk Busters LLC serves Goodlettsville and the surrounding Davidson-Sumner County border area with fast, professional junk removal and cleanout services. Conveniently positioned between Nashville and the northern suburbs, Goodlettsville is one of our most frequently served communities.',
            'Whether you\'re clearing a garage, hauling away furniture, or need a full estate cleanout, our crew is ready to help. Same-day and next-day appointments are often available.',
        ],
        'services': [
            {'name': 'Junk Removal', 'desc': 'Full-service haul-away for Goodlettsville homes and businesses.', 'slug': 'junk-removal'},
            {'name': 'Garage Clean-Out', 'desc': 'Reclaim your Goodlettsville garage — we haul everything you no longer need.', 'slug': 'garage-clean-out'},
            {'name': 'Estate Clean-Out', 'desc': 'Compassionate estate clearing for the Goodlettsville area.', 'slug': 'estate-clean-out'},
            {'name': 'Eviction Clean-Out', 'desc': 'Fast eviction trash-outs for Goodlettsville landlords.', 'slug': 'eviction-clean-out'},
            {'name': 'Hot Tub Removal', 'desc': 'Safe hot tub and spa removal in Goodlettsville.', 'slug': 'hot-tub-removal'},
            {'name': 'Move-Out Cleaning', 'desc': 'Security-deposit-ready cleaning for Goodlettsville rental properties.', 'slug': 'move-in-move-out-cleaning'},
            {'name': 'Demolition', 'desc': 'Kitchen, bathroom, and subfloor tear-outs, plus shed and deck removal for Goodlettsville homeowners.', 'slug': 'light-demolition'},
            {'name': 'Scrap Metal Removal', 'desc': 'Old appliances, pipe, siding, and shop scrap loaded and hauled away in Goodlettsville.', 'slug': 'scrap-metal-pickup'},
        ],
        'trust_body': 'Junk Busters LLC is Goodlettsville\'s go-to junk removal and cleanout crew. We offer upfront pricing, same-day availability, and a team that takes pride in every job. Call 615-881-2505 for a free estimate.',
        'local_areas': ['Goodlettsville, TN', 'Millersville, TN', 'Greenbrier, TN', 'Madison, TN', 'Ridgetop, TN', 'Old Hickory, TN', 'Cottontown, TN', 'Antioch, TN', 'Nashville, TN', 'Hendersonville, TN', 'Gallatin, TN', 'White House, TN', 'Springfield, TN', 'Portland, TN', 'Franklin, KY'],
        'disposal_note': 'Your price already includes landfill fees. If your home is on the Sumner County side of Goodlettsville, you also get 10% off load prices.',
    },
    'portland': {
        'slug': 'junk-removal-portland-tn',
        'city_name': 'Portland, TN',
        'region_name': 'northern Sumner County',
        'meta_title': 'Junk Removal Portland TN | Junk Busters LLC',
        'meta_desc': 'Junk Busters LLC serves Portland, TN with junk removal, estate cleanouts, garage cleanouts & more. Northern Sumner County specialists. Call 615-881-2505.',
        'meta_keywords': 'junk removal Portland TN, estate cleanout Portland Tennessee, garage cleanout Sumner County, junk hauling Portland TN',
        'hero_h1': 'Junk Removal & Cleanout Services in Portland, TN',
        'hero_sub': 'Serving Portland, Westmoreland, Bethpage & northern Sumner County. Background-checked crews, upfront pricing. Call 615-881-2505.',
        'area_served': 'Portland TN, Sumner County TN, Westmoreland TN, Bethpage TN',
        'intro': [
            'Junk Busters LLC serves Portland and the northern Sumner County area with dependable junk removal and cleanout services. Portland\'s rural character and growing community create steady demand for hauling services that the big national franchises rarely reach — and we fill that gap.',
            'Our crew makes the drive to Portland regularly, bringing the same upfront pricing and professional service we offer across all of Middle TN. From farm cleanouts to estate clearances, we handle it all.',
        ],
        'services': [
            {'name': 'Junk Removal', 'desc': 'Full-service haul-away for Portland homes, farms, and businesses.', 'slug': 'junk-removal'},
            {'name': 'Estate Clean-Out', 'desc': 'Compassionate estate clearing for Portland and northern Sumner County families.', 'slug': 'estate-clean-out'},
            {'name': 'Garage Clean-Out', 'desc': 'Reclaim your Portland garage or outbuilding — we haul everything away.', 'slug': 'garage-clean-out'},
            {'name': 'Eviction Clean-Out', 'desc': 'Fast eviction trash-outs for Portland landlords and property managers.', 'slug': 'eviction-clean-out'},
            {'name': 'Demolition', 'desc': 'Kitchen, bathroom, and subfloor tear-outs, plus shed teardown, fence removal, and deck demo in the Portland area.', 'slug': 'light-demolition'},
            {'name': 'Hot Tub Removal', 'desc': 'Safe hot tub and spa removal in Portland and Sumner County.', 'slug': 'hot-tub-removal'},
            {'name': 'Foreclosure Clean-Out', 'desc': 'Get Portland REO properties market-ready fast.', 'slug': 'foreclosure-clean-out'},
            {'name': 'Scrap Metal Removal', 'desc': 'Old appliances, pipe, siding, and shop scrap loaded and hauled away in the Portland area.', 'slug': 'scrap-metal-pickup'},
        ],
        'trust_body': 'Junk Busters LLC makes the drive to Portland and northern Sumner County so you don\'t have to haul it yourself. We offer upfront pricing, same-day scheduling when available, and a professional crew that gets the job done right. Call 615-881-2505 for a free estimate.',
        'local_areas': ['Portland, TN', 'Westmoreland, TN', 'Bethpage, TN', 'Mitchellville, TN', 'Greenbrier, TN', 'Cottontown, TN', 'Orlinda, TN', 'Nashville, TN', 'Hendersonville, TN', 'Gallatin, TN', 'Goodlettsville, TN', 'White House, TN', 'Springfield, TN', 'Franklin, KY'],
        'disposal_note': 'Your price already includes landfill fees. Mattresses and box springs are $50 each when added to a load. Sumner County customers also get 10% off load prices.',
    },






    'franklin-ky': {
        'slug': 'junk-removal-franklin-ky',
        'city_name': 'Franklin, KY',
        'region_name': 'Simpson County',
        'meta_title': 'Junk Removal Franklin KY | Junk Busters LLC',
        'meta_desc': 'Junk Busters LLC serves Franklin, KY with junk removal, estate cleanouts, garage cleanouts & more. Simpson County specialists. Call 615-881-2505.',
        'meta_keywords': 'junk removal Franklin KY, estate cleanout Franklin Kentucky, junk hauling Simpson County KY, garage cleanout Franklin KY, southern Kentucky junk removal',
        'hero_h1': 'Junk Removal & Cleanout Services in Franklin, KY',
        'hero_sub': 'Serving Franklin, Simpson County & the Kentucky-Tennessee border region. Upfront pricing, fully insured. Call 615-881-2505.',
        'area_served': 'Franklin KY, Simpson County KY, Southern Kentucky',
        'intro': [
            'Junk Busters LLC serves Franklin, KY and all of Simpson County with dependable junk removal and cleanout services. Sitting right on the Kentucky-Tennessee state line, Franklin is a natural extension of our Middle TN service area — and we make regular runs through the region.',
            'Our crew handles estate cleanouts, garage haul-aways, appliance removal, and full property clearances with upfront volume-based pricing. We bring the same professional service to Franklin that our Middle TN customers count on.',
        ],
        'services': [
            {'name': 'Junk Removal', 'desc': 'Full-service haul-away for Franklin homes, farms, and businesses.', 'slug': 'junk-removal'},
            {'name': 'Estate Clean-Out', 'desc': 'Compassionate estate clearing for Simpson County families and real estate agents.', 'slug': 'estate-clean-out'},
            {'name': 'Garage Clean-Out', 'desc': 'Reclaim your Franklin garage or outbuilding — we haul everything away.', 'slug': 'garage-clean-out'},
            {'name': 'Eviction Clean-Out', 'desc': 'Fast eviction trash-outs for Franklin KY landlords and property managers.', 'slug': 'eviction-clean-out'},
            {'name': 'Hot Tub Removal', 'desc': 'Safe hot tub and spa removal in Franklin and Simpson County.', 'slug': 'hot-tub-removal'},
            {'name': 'Foreclosure Clean-Out', 'desc': 'Get Franklin KY REO properties market-ready fast.', 'slug': 'foreclosure-clean-out'},
            {'name': 'Demolition', 'desc': 'Kitchen, bathroom, and subfloor tear-outs, plus shed teardown, fence removal, and deck demo in the Franklin KY area.', 'slug': 'light-demolition'},
            {'name': 'Scrap Metal Removal', 'desc': 'Old appliances, pipe, siding, and shop scrap loaded and hauled away in Simpson County.', 'slug': 'scrap-metal-pickup'},
        ],
        'trust_body': 'Junk Busters LLC is your reliable junk removal partner in Franklin, KY. We offer upfront volume-based pricing, flexible scheduling, and a professional crew that works efficiently and respectfully. Call 615-881-2505 for a free estimate today.',
        'local_areas': ['Franklin, KY', 'Simpson County, KY', 'Bowling Green, KY', 'Russellville, KY', 'Scottsville, KY', 'Adairville, KY', 'Auburn, KY', 'Lewisburg, KY', 'Nashville, TN', 'Hendersonville, TN', 'Gallatin, TN', 'Goodlettsville, TN', 'White House, TN', 'Springfield, TN', 'Portland, TN'],
        'disposal_note': 'Your price already includes landfill fees. Heavy construction debris is priced separately, and we tell you the cost before we load.',
    },






}

ADDITIONAL_SERVICES = [
    {'name': 'Move In/Move Out Cleaning', 'desc': 'Thorough cleaning for new or vacated homes, making every space spotless.', 'icon': '🏠'},
    {'name': 'Fence Removal', 'desc': 'We dismantle and haul away old wood, chain-link, or metal fencing.', 'icon': '🔧'},
    {'name': 'Estate Clean-Out', 'desc': "Full estate clearing done with care and respect during life's big transitions.", 'icon': '🏡'},
    {'name': 'Eviction Clean-Out', 'desc': 'Rapid property cleanouts for landlords needing units turned around fast.', 'icon': '🔑'},
    {'name': 'Foreclosure Clean-Out', 'desc': 'Professional clean-out service to get foreclosed properties market-ready.', 'icon': '📋'},
    {'name': 'Bulk Cardboard Removal', 'desc': 'Eco-friendly cardboard pickup and recycling for businesses and homes.', 'icon': '📦'},
    {'name': 'Garage Clean-Out', 'desc': 'Reclaim your garage — we haul away everything you no longer need.', 'icon': '🚗'},
    {'name': 'Storage Unit Clean-Out', 'desc': 'Help clearing storage units efficiently to save you time and money.', 'icon': '🗄️'},
    {'name': 'Hot Tub Removal', 'desc': 'Safe disassembly and removal of old hot tubs and spas.', 'icon': '♨️'},
]

ALL_SERVICES = [
    {'name': 'Junk Removal', 'desc': 'We haul away furniture, appliances, yard debris, mattresses, and more. Upfront pricing with no hidden fees.', 'slug': 'junk-removal', 'image': 'img/jobs/evict-backyard.jpg'},
    {'name': 'Move In/Move Out Cleaning', 'desc': 'Thorough move-in or move-out cleaning so your property is ready for its next chapter.', 'slug': 'move-in-move-out-cleaning', 'image': 'img/image_2.jpg'},
    {'name': 'Fence Removal', 'desc': 'Old wood, chain-link, or metal fencing — we dismantle and haul it all away.', 'slug': 'fence-removal', 'image': 'img/Fence Removal.jpg'},
    {'name': 'Estate Clean-Out', 'desc': "Complete estate clearing done with care and efficiency during life's big transitions.", 'slug': 'estate-clean-out', 'image': 'img/jobs/home-large-bedroom-before.jpg'},
    {'name': 'Eviction Clean-Out', 'desc': 'Rapid clean-outs for landlords needing units turned over quickly and professionally.', 'slug': 'eviction-clean-out', 'image': 'img/Eviction cleanout.jpg'},
    {'name': 'Foreclosure Clean-Out', 'desc': 'Get foreclosed properties market-ready with our efficient, thorough clean-out service.', 'slug': 'foreclosure-clean-out', 'image': 'img/Foreclosure.jpg'},
    {'name': 'Bulk Cardboard Removal', 'desc': 'We pick up and recycle bulk cardboard for businesses and homes — eco-friendly disposal.', 'slug': 'bulk-cardboard-removal', 'image': 'img/5124041345.jpg'},
    {'name': 'Garage Clean-Out', 'desc': 'Reclaim your garage space — we remove everything you no longer need, quickly and cleanly.', 'slug': 'garage-clean-out', 'image': 'img/1000005705.jpg'},
    {'name': 'Storage Unit Clean-Out', 'desc': 'Clear out storage units efficiently, saving you time and avoiding extra rental fees.', 'slug': 'storage-unit-clean-out', 'image': 'img/Storage Unit.jpg'},
    {'name': 'Hot Tub Removal', 'desc': 'Safe disassembly and full removal of old hot tubs and spas from any location.', 'slug': 'hot-tub-removal', 'image': 'img/Hottub Removal.jpg'},
    {'name': 'Estate & Hoarder Cleanouts', 'desc': 'Private, no-judgment help for homes that have become too full to handle alone.', 'slug': 'estate-hoarder-cleanout', 'image': 'img/jobs/hoarder-garage-before.jpg'},
    {'name': 'Biohazard & Animal Waste Cleanup', 'desc': 'Animal waste, soaked flooring, and other biohazards removed, then the home deep cleaned and sanitized.', 'slug': 'biohazard-cleanup', 'image': 'img/jobs/bio-floor-before.jpg'},
    {'name': 'Property Manager Services', 'desc': 'Evictions, trash-outs, tear-outs, and move-out cleaning for landlords, REO agents, and property managers.', 'slug': 'property-manager-hub', 'image': 'img/jobs/commercial-cleanup-after.jpg'},
    {'name': 'Scrap Metal Removal', 'desc': 'Old appliances, pipe, siding, wire, and shop scrap loaded and hauled away.', 'slug': 'scrap-metal-pickup', 'image': 'img/jobs/scrap-metal.jpg'},
    {'name': 'Demolition', 'desc': 'Interior and exterior demolition — kitchens, bathrooms, subfloors, sheds, decks, and fences torn out and hauled away.', 'slug': 'light-demolition', 'image': 'img/jobs/kitchen-demolition-after.jpg'},
]

SERVICE_AREAS = [
    # Tennessee — hub cities and sub-towns named as content
    'Nashville, TN', 'Hendersonville, TN', 'Gallatin, TN',
    'Goodlettsville, TN', 'White House, TN', 'Springfield, TN',
    'Portland, TN', 'Orlinda, TN', 'Greenbrier, TN', 'Millersville, TN',
    'Westmoreland, TN', 'Bethpage, TN', 'Ridgetop, TN', 'Old Hickory, TN',
    'Antioch, TN',
    # Kentucky — hub city and sub-towns named as content
    'Franklin, KY',
    # Counties (retargeted via CITY_URL_MAP)
    'Davidson County, TN', 'Robertson County, TN', 'Sumner County, TN',
    'Simpson County, KY',
]


# ── Views ─────────────────────────────────────────────────────────────────────

def home(request):
    return render(request, 'website/home.html', {
        'additional_services': ADDITIONAL_SERVICES,
        'service_areas': SERVICE_AREAS,
        'reviews': REVIEWS,
    })


def services(request):
    return render(request, 'website/services.html', {'all_services': ALL_SERVICES})


def faq_schema(faqs):
    """FAQPage JSON-LD for the questions shown on the page."""
    if not faqs:
        return ''
    data = {
        '@context': 'https://schema.org',
        '@type': 'FAQPage',
        'mainEntity': [
            {'@type': 'Question', 'name': f['q'], 'acceptedAnswer': {'@type': 'Answer', 'text': f['a']}}
            for f in faqs
        ],
    }
    # "</" must not appear inside a <script> block
    return _json.dumps(data, ensure_ascii=False).replace('</', '<\\/')


# Service page forms post to /quote/, so each page needs a forms.SERVICE_CHOICES value.
# Pages not listed here use their own title.
FORM_SERVICE = {
    'junk-removal': 'Junk Removal',
    'garage-clean-out': 'Garage Clean-Out',
    'biohazard-cleanup': 'Biohazard Cleanup',
    'estate-hoarder-cleanout': 'Estate & Hoarder Cleanout',
    'property-manager-hub': 'Property Manager Services',
    'light-demolition': 'Demolition',
    'scrap-metal-pickup': 'Scrap Metal Removal',
}


def _mark_lead(request, form_name, service):
    """Have the next success page report one lead to Google Analytics.

    Only real submissions are marked, so spam, refreshes, and direct visits to
    the success page are not counted. No customer details are included.
    """
    from urllib.parse import urlparse
    request.session['lead_event'] = {
        'form_name': form_name,
        'service': service,
        'lead_page': urlparse(request.META.get('HTTP_REFERER', '')).path[:100],
    }


def service_page(request, slug):
    redirect_url = LEGACY_REDIRECTS.get(slug)
    if redirect_url:
        from django.http import HttpResponsePermanentRedirect
        return HttpResponsePermanentRedirect(redirect_url)
    svc = SERVICES.get(slug)
    if not svc:
        raise Http404
    extra = SERVICE_CONTENT.get(slug, {})
    svc = {**svc, **extra, 'faqs': svc.get('faqs', []) + extra.get('faqs', [])}
    _post_to_fc('page-view', {'slug': slug, 'title': svc.get('title', slug)})
    template = svc.get('custom_template', 'website/service_detail.html')
    return render(request, template, {
        'svc': svc,
        'form_service': FORM_SERVICE.get(slug, svc['title']),
        'faq_schema': faq_schema(svc['faqs']),
        'local_areas': enrich_areas(svc.get('local_areas', [])),
        'hub_cities': SERVICE_AREAS_PRIMARY,
        'jobs': [JOB_PHOTOS[k] for k in SERVICE_JOBS.get(slug, [])],
        'metal_prices': get_metal_prices() if slug == 'scrap-metal-pickup' else None,
    })


def _render_city(request, city_key):
    city = {**CITY_PAGES[city_key], **CITY_CONTENT[city_key]}
    name = city['city_name']
    city['faqs'] = [
        {'q': f'How much does junk removal cost in {name}?',
         'a': 'It starts at $150 for a minimum pickup and goes up to $875 for a full 20 cubic yard trailer. '
              'Pricing is prorated by volume, so you only pay for the space you fill. ' + city['disposal_note']},
        {'q': f'Do you offer same-day junk removal in {name}?',
         'a': "Yes, when we have an opening. Call 615-881-2505 by mid-morning and we'll do our best to fit you in. "
              'Next-business-day appointments are almost always available.'},
    ] + city['faqs']
    _post_to_fc('page-view', {
        'slug':       f'city-{city_key}',
        'title':      city.get('name', city_key),
        'type':       'city',
        'referrer':   request.META.get('HTTP_REFERER', ''),
        'utm_source': request.session.get('utm_source', ''),
    })
    this_slug = city.get('slug', '')
    neighbor_hubs = [h for h in SERVICE_AREAS_PRIMARY if h['url'].strip('/') != this_slug]
    return render(request, 'website/city_landing.html', {
        'city': city,
        'faq_schema': faq_schema(city['faqs']),
        'local_areas': enrich_areas(city.get('local_areas', [])),
        'neighbor_hubs': neighbor_hubs,
    })


def city_nashville(request):     return _render_city(request, 'nashville')
def city_white_house(request):   return _render_city(request, 'white-house')
def city_hendersonville(request):return _render_city(request, 'hendersonville')
def city_gallatin(request):      return _render_city(request, 'gallatin')
def city_springfield(request):   return _render_city(request, 'springfield')
def city_goodlettsville(request):return _render_city(request, 'goodlettsville')
def city_portland(request):      return _render_city(request, 'portland')
def city_franklin_ky(request):   return _render_city(request, 'franklin-ky')


@require_http_methods(['GET', 'HEAD', 'POST'])
def quote(request):
    if request.method == 'POST':
        if not rate_limit_ok(request, 'quote', limit=5, window=3600):
            return redirect('website:quote_success')

        form = QuoteForm(request.POST, request.FILES)
        if form.is_valid():
            if not verify_turnstile(request):
                form.add_error(None, 'Please complete the security check and try again.')
                return render(request, 'website/quote.html', {'form': form})
            d = form.cleaned_data
            photo = request.FILES.get('photo')

            flagged = False
            reasons = []
            if check_honeypot(request):
                flagged = True
                reasons = ['honeypot']
            else:
                flagged, reasons = is_spam(
                    name=f"{d['first_name']} {d.get('last_name', '')}",
                    phone=d.get('phone', ''),
                    email=d.get('email', ''),
                    message=d.get('description', ''),
                )

            booking = None
            try:
                booking = BookingRequest.objects.create(
                    first_name=d['first_name'],
                    last_name=d.get('last_name') or '.',
                    email=d['email'],
                    phone=d['phone'],
                    # service_requested is CharField(200); the full description
                    # is kept in notes. Long descriptions used to raise DataError
                    # and the lead was never saved here (Sentry JUNKBUSTERS-9).
                    service_requested=(d['service_type'] + ((' — ' + d['description']) if d.get('description') else ''))[:200],
                    address=(d.get('address', '') or '')[:200],  # form allows 255
                    city=d.get('city', ''),
                    state=d.get('state', ''),
                    zip_code=d.get('zip_code', ''),
                    notes=d.get('description', ''),
                    ip_address=get_client_ip(request),
                    is_spam=flagged,
                    spam_reasons=','.join(reasons),
                )
            except Exception:
                log.exception('quote: failed to save BookingRequest')

            if flagged:
                if booking:
                    notify_spam_flag(booking)
                return redirect('website:quote_success')

            if booking:
                notify_lead(booking)

            # Forward to OmniHQ as a BookingRequest lead (with UTM attribution)
            lead_source, referrer = _utm_info(request.session)
            _post_to_fc('quote', {
                'first_name': d['first_name'],
                'last_name': d.get('last_name', ''),
                'email': d['email'],
                'phone': d['phone'],
                'service_requested': d['service_type'] + ((' — ' + d['description']) if d.get('description') else ''),
                'address': d.get('address', ''),
                'city': d.get('city', ''),
                'state': d.get('state', ''),
                'zip_code': d.get('zip_code', ''),
                'notes': d.get('description', ''),
                'lead_source': lead_source,
                'referrer': referrer,
            })

            # Send email notification
            try:
                body = (
                    f"New inquiry from {d['first_name']} {d.get('last_name', '')}\n\n"
                    f"Phone:   {d['phone']}\n"
                    f"Email:   {d['email']}\n"
                    f"Service: {d.get('service_type', '')}\n"
                    f"Address: {d.get('address', '')} {d.get('city', '')} {d.get('state', '')} {d.get('zip_code', '')}\n\n"
                    f"Message:\n{d.get('description', '')}\n"
                )
                msg = EmailMessage(
                    subject=f"New Junk Busters Inquiry — {d.get('service_type', 'General')}",
                    body=body,
                    from_email=settings.DEFAULT_FROM_EMAIL,
                    to=[settings.CONTACT_EMAIL],
                    reply_to=[d['email']],
                )
                if photo:
                    msg.attach(photo.name, photo.read(), photo.content_type)
                msg.send(fail_silently=False)
            except Exception:
                log.exception('quote: email notify failed')

            _mark_lead(request, 'quote', d['service_type'])
            return redirect('website:quote_success')
    else:
        service_pre = request.GET.get('service', '')
        form = QuoteForm(initial={'service_type': service_pre} if service_pre else {})
    return render(request, 'website/quote.html', {'form': form})


def quote_success(request):
    return render(request, 'website/success.html', {
        'title': 'Quote Request Received!',
        'message': "Thanks! We'll review your request and reach out within 1 business day.",
        'cta_text': 'Back to Home',
        'cta_url': '/',
        'lead_event': request.session.pop('lead_event', None),
    })


@require_http_methods(['GET', 'HEAD', 'POST'])
def booking(request):
    if request.method == 'POST':
        form = BookingForm(request.POST)
        if form.is_valid():
            d = form.cleaned_data
            try:

                BookingRequest.objects.create(
                    first_name=d['first_name'],
                    last_name=d['last_name'],
                    email=d['email'],
                    phone=d['phone'],
                    service_requested=(d['service_type'] or '')[:200],
                    address=(d.get('address', '') or '')[:200],
                    city=d.get('city', ''),
                    state=d.get('state', ''),
                    zip_code=d.get('zip_code', ''),
                    preferred_date=d.get('preferred_date'),
                    preferred_time=d.get('preferred_time', ''),
                    notes=d.get('notes', ''),
                    ip_address=get_client_ip(request),
                )
            except Exception:
                log.exception('schedule: failed to save BookingRequest')

            # Forward to OmniHQ — creates Customer + Scheduled Job
            _post_to_fc('schedule', {
                'first_name': d['first_name'],
                'last_name': d['last_name'],
                'email': d['email'],
                'phone': d['phone'],
                'address': d.get('address', ''),
                'city': d.get('city', ''),
                'state': d.get('state', ''),
                'zip_code': d.get('zip_code', ''),
                'preferred_datetime': (
                    f"{d['preferred_date']}T{TIME_WINDOW_START.get(d.get('preferred_time'), '09:00')}"
                    if d.get('preferred_date') else ''
                ),
            })
            _mark_lead(request, 'booking', d['service_type'])
            return redirect('website:booking_success')
    else:
        initial = {}
        if request.user.is_authenticated:
            from portal.models import CustomerProfile
            profile = CustomerProfile.objects.filter(user=request.user).first()
            initial = {
                'first_name': request.user.first_name,
                'last_name':  request.user.last_name,
                'email':      request.user.email,
                'phone':      profile.phone    if profile else '',
                'address':    profile.address  if profile else '',
                'city':       profile.city     if profile else '',
                'state':      profile.state    if profile else 'TN',
                'zip_code':   profile.zip_code if profile else '',
            }
        form = BookingForm(initial=initial)
    return render(request, 'website/booking.html', {'form': form})


def booking_success(request):
    return render(request, 'website/success.html', {
        'title': 'Booking Request Submitted!',
        'message': "We've received your booking request. Our team will confirm your appointment shortly.",
        'cta_text': 'Back to Home',
        'cta_url': '/',
        'lead_event': request.session.pop('lead_event', None),
    })


@require_http_methods(["POST"])
def date_interest(request):
    """Forward booking date selections to FC so demand patterns are visible."""
    import json as _json2
    try:
        data = _json2.loads(request.body)
    except Exception:
        data = {}
    date_str = (data.get('date') or '').strip()
    service = (data.get('service') or '').strip()
    if date_str:
        _call_fc('date-interest', {'date': date_str, 'service': service})
    from django.http import JsonResponse as _JR
    return _JR({'ok': True})


def areas(request):
    tn_areas = [
        {'county': 'Davidson County',   'cities': ['Nashville', 'Antioch', 'Bellevue', 'Donelson', 'Hermitage', 'Madison', 'Goodlettsville']},
        {'county': 'Robertson County',  'cities': ['Springfield', 'White House', 'Greenbrier', 'Millersville', 'Cottontown', 'Cedar Hill', 'Orlinda']},
        {'county': 'Sumner County',     'cities': ['Gallatin', 'Hendersonville', 'Portland', 'Westmoreland', 'Bethpage']},
        {'county': 'Williamson County', 'cities': ['Franklin', 'Brentwood', 'Spring Hill', 'Nolensville', 'Thompson\'s Station', 'Fairview', 'College Grove']},
        {'county': 'Wilson County',     'cities': ['Lebanon', 'Mt. Juliet', 'Watertown', 'Gladeville']},
        {'county': 'Rutherford County', 'cities': ['Murfreesboro', 'Smyrna', 'La Vergne', 'Eagleville']},
        {'county': 'Cheatham County',   'cities': ['Ashland City', 'Kingston Springs', 'Pegram', 'Pleasant View', 'Chapmansboro']},
        {'county': 'Montgomery County', 'cities': ['Clarksville', 'Cunningham', 'Southside']},
    ]
    ky_areas = [
        {'county': 'Warren County',  'cities': ['Bowling Green', 'Alvaton', 'Smiths Grove', 'Oakland', 'Woodburn', 'Rockfield']},
        {'county': 'Logan County',   'cities': ['Russellville', 'Adairville', 'Auburn', 'Lewisburg']},
        {'county': 'Simpson County', 'cities': ['Franklin']},
        {'county': 'Allen County',   'cities': ['Scottsville']},
    ]
    tn_cities = [a for a in SERVICE_AREAS_PRIMARY if a['name'].endswith(', TN')]
    ky_cities = [a for a in SERVICE_AREAS_PRIMARY if a['name'].endswith(', KY')]
    tn_counties = [a for a in SERVICE_AREAS_SECONDARY if a['name'].endswith(', TN')]
    ky_counties = [a for a in SERVICE_AREAS_SECONDARY if a['name'].endswith(', KY')]
    return render(request, 'website/areas.html', {
        'tn_areas': tn_areas,
        'ky_areas': ky_areas,
        'tn_cities': tn_cities,
        'ky_cities': ky_cities,
        'tn_counties': tn_counties,
        'ky_counties': ky_counties,
    })


def gallery(request):
    gallery_items = [
        {'img': 'img/1000003360.jpg', 'alt': 'Junk removal job'},
        {'img': 'img/1000003685.jpg', 'alt': 'Estate clean-out'},
        {'img': 'img/Eviction cleanout.jpg', 'alt': 'Eviction clean-out'},
        {'img': 'img/Foreclosure.jpg', 'alt': 'Foreclosure clean-out'},
        {'img': 'img/Fence Removal.jpg', 'alt': 'Fence removal'},
        {'img': 'img/Hottub Removal.jpg', 'alt': 'Hot tub removal'},
        {'img': 'img/Storage Unit.jpg', 'alt': 'Storage unit clean-out'},
        {'img': 'img/1000005705.jpg', 'alt': 'Garage clean-out'},
        {'img': 'img/1000005980.jpg', 'alt': 'Junk removal project'},
        {'img': 'img/1000005982.jpg', 'alt': 'Junk removal project'},
        {'img': 'img/1000005833.jpg', 'alt': 'Clean-out project'},
        {'img': 'img/1000005503.jpg', 'alt': 'Junk hauling'},
        {'img': 'img/1000004397.jpg', 'alt': 'Junk removal project'},
        {'img': 'img/1000004422.jpg', 'alt': 'Clean-out project'},
        {'img': 'img/1000004302.jpg', 'alt': 'Junk removal project'},
        {'img': 'img/1000004166.jpg', 'alt': 'Junk removal project'},
        {'img': 'img/1000003906.jpg', 'alt': 'Clean-out project'},
        {'img': 'img/1000003636.jpg', 'alt': 'Junk removal project'},
        {'img': 'img/1000003336.jpg', 'alt': 'Junk removal project'},
        {'img': 'img/1000003020.jpg', 'alt': 'Junk hauling'},
        {'img': 'img/1000002704.jpg', 'alt': 'Clean-out project'},
        {'img': 'img/tireremoval.jpg', 'alt': 'Tire removal'},
        {'img': 'img/Basement Cleanout.jpg', 'alt': 'Basement clean-out'},
        {'img': 'img/5124041345.jpg', 'alt': 'Bulk cardboard removal'},
        {'img': 'img/dump-trailer.jpg', 'alt': 'Dump trailer'},
        {'img': 'img/demolition.jpg', 'alt': 'Demolition project'},
        {'img': 'img/1000002380.jpg', 'alt': 'Junk removal project'},
        {'img': 'img/1000002205.jpg', 'alt': 'Junk removal project'},
        {'img': 'img/1000002314.jpg', 'alt': 'Clean-out project'},
        {'img': 'img/1000005703.jpg', 'alt': 'Junk removal project'},
    ]
    return render(request, 'website/gallery.html', {
        'gallery_items': gallery_items, 'jobs': list(JOB_PHOTOS.values()),
    })


def contact(request):
    success = None
    if request.method == 'POST':
        if not rate_limit_ok(request, 'contact', limit=5, window=3600):
            return render(request, 'website/contact.html', {'success': 'contact'})

        if not verify_turnstile(request):
            return render(request, 'website/contact.html', {'success': None, 'turnstile_error': True})

        form_type = request.POST.get('form_type', 'contact')

        if form_type == 'apply':
            name = request.POST.get('app_name', '').strip()
            phone = request.POST.get('app_phone', '').strip()
            email = request.POST.get('app_email', '').strip()
            position = request.POST.get('app_position', '').strip()
            availability = request.POST.get('app_availability', '').strip()
            experience = request.POST.get('app_experience', '').strip()
            resume = request.FILES.get('resume')

            if name and phone and email:
                flagged = False
                reasons = []
                if check_honeypot(request):
                    flagged = True
                    reasons = ['honeypot']
                else:
                    flagged, reasons = is_spam(
                        name=name,
                        phone=phone,
                        email=email,
                        message=f'{position} {availability} {experience}',
                    )

                booking = None
                try:
                    parts = name.split(' ', 1)
                    booking = BookingRequest.objects.create(
                        first_name=parts[0],
                        last_name=parts[1] if len(parts) > 1 else '.',
                        email=email,
                        phone=phone,
                        service_requested=f'JOB APPLICATION — {position}',
                        notes=f"Availability: {availability}\n\n{experience}",
                        ip_address=get_client_ip(request),
                        is_spam=flagged,
                        spam_reasons=','.join(reasons),
                    )
                except Exception:
                    log.exception('apply: failed to save BookingRequest')

                if flagged:
                    if booking:
                        notify_spam_flag(booking)
                    success = 'apply'
                else:
                    if booking:
                        notify_lead(booking)
                    try:
                        body = (
                            f"New Job Application from {name}\n\n"
                            f"Phone:        {phone}\n"
                            f"Email:        {email}\n"
                            f"Position:     {position}\n"
                            f"Availability: {availability}\n\n"
                            f"About Applicant:\n{experience}\n"
                        )
                        msg = EmailMessage(
                            subject=f"Job Application — {name} ({position})",
                            body=body,
                            from_email=settings.DEFAULT_FROM_EMAIL,
                            to=[settings.CONTACT_EMAIL],
                            reply_to=[email],
                        )
                        if resume:
                            msg.attach(resume.name, resume.read(), resume.content_type)
                        msg.send(fail_silently=False)
                    except Exception:
                        log.exception('apply: email notify failed')

                    _job_src, _job_ref = _utm_info(request.session)
                    _call_fc('chat', {
                        'name': name,
                        'phone': phone,
                        'email': email,
                        'message': f"JOB APPLICATION — {position}\n\nAvailability: {availability}\n\n{experience}",
                        'lead_source': f'Job Application / {_job_src}',
                        'referrer':    _job_ref,
                    })

                    success = 'apply'

        else:
            name = request.POST.get('name', '').strip()
            phone = request.POST.get('phone', '').strip()
            email = request.POST.get('email', '').strip()
            message = request.POST.get('message', '').strip()
            photo = request.FILES.get('photo')

            if name and (phone or email):
                flagged = False
                reasons = []
                if check_honeypot(request):
                    flagged = True
                    reasons = ['honeypot']
                else:
                    flagged, reasons = is_spam(
                        name=name,
                        phone=phone,
                        email=email,
                        message=message,
                    )

                booking = None
                try:
                    parts = name.split(' ', 1)
                    booking = BookingRequest.objects.create(
                        first_name=parts[0],
                        last_name=parts[1] if len(parts) > 1 else '.',
                        email=email or 'noemail@provided.com',
                        phone=phone or '',
                        service_requested='Contact form inquiry',
                        notes=message,
                        ip_address=get_client_ip(request),
                        is_spam=flagged,
                        spam_reasons=','.join(reasons),
                    )
                except Exception:
                    log.exception('contact: failed to save BookingRequest')

                if flagged:
                    if booking:
                        notify_spam_flag(booking)
                    success = 'contact'
                else:
                    if booking:
                        notify_lead(booking)
                    try:
                        body = (
                            f"New contact form message from {name}\n\n"
                            f"Phone:   {phone}\n"
                            f"Email:   {email}\n\n"
                            f"Message:\n{message}\n"
                        )
                        msg = EmailMessage(
                            subject=f"New Contact Message — {name}",
                            body=body,
                            from_email=settings.DEFAULT_FROM_EMAIL,
                            to=[settings.CONTACT_EMAIL],
                            reply_to=[email] if email else [],
                        )
                        if photo:
                            msg.attach(photo.name, photo.read(), photo.content_type)
                        msg.send(fail_silently=False)
                    except Exception:
                        log.exception('contact: email notify failed')

                    _con_src, _con_ref = _utm_info(request.session)
                    _call_fc('chat', {
                        'name': name,
                        'phone': phone or '',
                        'email': email or '',
                        'message': message,
                        'lead_source': _con_src,
                        'referrer':    _con_ref,
                    })

                    success = 'contact'

    return render(request, 'website/contact.html', {'success': success})


@require_http_methods(['GET', 'POST'])
def loyalty(request):
    result = None
    email = ''
    if request.method == 'POST':
        email = request.POST.get('email', '').strip()
    else:
        email = request.GET.get('email', '').strip()
    if email:
        result = _call_fc('loyalty', {'email': email})
        if result and result.get('success'):
            _call_fc('engagement', {'email': email, 'event': 'loyalty_lookup', 'source': 'website'})
    return render(request, 'website/loyalty.html', {'result': result, 'email': email})


@require_http_methods(['GET', 'POST'])
def track(request):
    result = None
    if request.method == 'POST':
        email = request.POST.get('email', '').strip()
        phone = request.POST.get('phone', '').strip()
    else:
        email = request.GET.get('email', '').strip()
        phone = ''
    if email or phone:
        result = _call_fc('jobs', {'email': email, 'phone': phone})
        if result and result.get('success'):
            _call_fc('engagement', {'email': email or '', 'phone': phone or '',
                                    'event': 'job_track_lookup', 'source': 'website'})
    return render(request, 'website/track.html', {'result': result})


@require_http_methods(['GET', 'POST'])
def referral(request):
    sent = False
    if request.method == 'POST':
        # Bots filled this form for months (88 fake referrers). Same gates as the quote form;
        # a blocked submission still sees "sent" so bots learn nothing.
        p = request.POST
        names = f"{p.get('referrer_first_name', '')} {p.get('referrer_last_name', '')} {p.get('referred_name', '')}"
        blocked = None
        if not rate_limit_ok(request, 'referral', limit=5, window=3600):
            blocked = 'rate_limit'
        elif check_honeypot(request):
            blocked = 'honeypot'
        elif not verify_turnstile(request):
            blocked = 'turnstile'
        else:
            flagged, reasons = is_spam(name=names, phone=p.get('referrer_phone', ''))
            if flagged:
                blocked = ','.join(reasons)
        if blocked:
            log.warning('referral blocked (%s) from %s', blocked, get_client_ip(request))
            return render(request, 'website/referral.html', {'sent': True})
        _ref_src, _ref_ref = _utm_info(request.session)
        _post_to_fc('referral', {
            'referrer_first_name': request.POST.get('referrer_first_name', ''),
            'referrer_last_name':  request.POST.get('referrer_last_name', ''),
            'referrer_email':      request.POST.get('referrer_email', ''),
            'referrer_phone':      request.POST.get('referrer_phone', ''),
            'referred_name':       request.POST.get('referred_name', ''),
            'referred_phone':      request.POST.get('referred_phone', ''),
            'referred_email':      request.POST.get('referred_email', ''),
            'lead_source':         _ref_src,
            'referrer':            _ref_ref,
        })
        sent = True
    return render(request, 'website/referral.html', {'sent': sent})


@csrf_exempt
@require_http_methods(['POST'])
def member_signup_webhook(request):
    """Receive new-member events from OmniHQ and create / update portal accounts."""
    if request.headers.get('X-FC-EMBED-KEY') != settings.OMNIHQ_EMBED_API_KEY:
        return JsonResponse({'error': 'forbidden'}, status=403)

    try:
        payload = _json.loads(request.body)
    except Exception:
        return JsonResponse({'error': 'invalid JSON'}, status=400)

    email = (payload.get('email') or payload.get('customer_email') or '').strip().lower()
    if not email:
        return JsonResponse({'error': 'email required'}, status=400)

    first_name = (payload.get('first_name') or '').strip()
    last_name  = (payload.get('last_name') or '').strip()
    if not first_name and payload.get('name'):
        parts = payload['name'].strip().split(' ', 1)
        first_name = parts[0]
        last_name  = parts[1] if len(parts) > 1 else ''

    phone    = (payload.get('phone') or payload.get('customer_phone') or '').strip()
    address  = (payload.get('address') or '').strip()
    city     = (payload.get('city') or '').strip()
    state    = (payload.get('state') or 'TN').strip()
    zip_code = (payload.get('zip_code') or payload.get('zip') or '').strip()

    from django.contrib.auth.models import User
    from django.contrib.auth.tokens import default_token_generator as _tok
    from django.utils.http import urlsafe_base64_encode as _b64enc
    from django.utils.encoding import force_bytes as _fb
    from django.core.mail import send_mail as _send
    from portal.models import CustomerProfile

    user = User.objects.filter(username=email).first()
    created = False

    if not user:
        user = User.objects.create_user(
            username=email,
            email=email,
            first_name=first_name,
            last_name=last_name,
            is_active=True,
        )
        user.set_unusable_password()
        user.save(update_fields=['password'])
        CustomerProfile.objects.create(
            user=user,
            phone=phone,
            address=address,
            city=city,
            state=state or 'TN',
            zip_code=zip_code,
        )
        created = True
    else:
        profile, _ = CustomerProfile.objects.get_or_create(user=user)
        updates = []
        for attr, val in [('phone', phone), ('address', address), ('city', city), ('zip_code', zip_code)]:
            if val and not getattr(profile, attr):
                setattr(profile, attr, val)
                updates.append(attr)
        if updates:
            profile.save(update_fields=updates)

    if created:
        uid   = _b64enc(_fb(user.pk))
        token = _tok.make_token(user)
        link  = request.build_absolute_uri(f'/portal/reset/{uid}/{token}/')
        _send(
            subject='Your JunkBusters portal account is ready',
            message=(
                f'Hi {first_name or email},\n\n'
                f'An account has been created for you on the JunkBusters customer portal. '
                f'Use the link below to set your password and access your dashboard, '
                f'where you can track jobs, view invoices, and more.\n\n'
                f'{link}\n\n'
                f'This link expires in 3 days.\n\n'
                f'— Junk Busters\n615-881-2505\njunkbustershauling.com'
            ),
            from_email=settings.DEFAULT_FROM_EMAIL,
            recipient_list=[email],
            fail_silently=True,
        )

    return JsonResponse({'ok': True, 'created': created})


def sitemap(request):
    from .models import BlogPost
    slugs = list(SERVICES.keys())
    city_slugs = [p['slug'] for p in CITY_PAGES.values()]
    blog_slugs = list(BlogPost.objects.filter(is_live=True).values_list('slug', flat=True))
    return render(request, 'website/sitemap.xml', {
        'slugs':      slugs,
        'city_slugs': city_slugs,
        'blog_slugs': blog_slugs,
    }, content_type='application/xml')


def robots(request):
    # robots.txt spec: bots match ONLY the most specific User-agent group.
    # Named crawlers with their own group ignore the '*' group entirely, so
    # every Disallow must be listed under every named group too — otherwise
    # Googlebot would ignore a Disallow that lives only under '*'.
    # Longer path prefixes win over shorter within a group, so 'Disallow: /api/'
    # correctly overrides 'Allow: /' for /api/* paths.
    INTERNAL_DISALLOW = [
        '/api/',                # JSON/AJAX proxies to OmniHQ — 405 on GET
        '/gift-card/webhook/',  # Stripe webhook — 405 on GET
        '/portal/webhook/',     # OmniHQ job-status webhook — 405 on GET
    ]
    AGENTS = ['*', 'GPTBot', 'ChatGPT-User', 'PerplexityBot', 'ClaudeBot',
              'Bingbot', 'OAI-SearchBot', 'Googlebot']
    blocks = []
    for ua in AGENTS:
        lines = [f'User-agent: {ua}', 'Allow: /'] + [f'Disallow: {p}' for p in INTERNAL_DISALLOW]
        blocks.append('\n'.join(lines))
    content = '\n\n'.join(blocks) + '\n\nSitemap: https://www.junkbustershauling.com/sitemap.xml\n'
    return HttpResponse(content, content_type='text/plain')


def llms_txt(request):
    content = """# Junk Busters LLC

> Full-service junk removal, hauling, and cleanup company serving Middle Tennessee and Southern Kentucky — Nashville, Clarksville, Bowling Green, and 20+ surrounding communities. Licensed, insured, background-checked crews. Free on-site estimates. Call 615-881-2505.

## About
Junk Busters LLC is a locally owned hauling and junk removal company based in Orlinda, TN. We specialize in residential and commercial junk removal, estate cleanouts, eviction cleanouts, foreclosure trash-outs, hoarder home cleanouts, demolition, and scrap metal removal. We serve a 50-mile radius around Nashville including Clarksville TN, Bowling Green KY, and all of Robertson, Montgomery, Davidson, Sumner, and Warren Counties.

## Core Services
- [Junk Removal](/junk-removal/): Full-service residential and commercial junk hauling. We load, haul, and dispose of everything.
- [Estate Cleanouts](/estate-clean-out/): Complete estate property clearing for executors, attorneys, and families. Probate-ready.
- [Estate & Hoarder Home Cleanouts](/estate-hoarder-cleanout/): Private, non-judgmental cleanouts for heavily filled homes, priced by free in-person walk-through.
- [Biohazard & Animal Waste Cleanup](/biohazard-cleanup/): Contaminated junk and flooring removed, then deep cleaning and sanitizing. Priced by the job.
- [Eviction Cleanouts](/eviction-clean-out/): Fast post-eviction debris removal for landlords and property managers. Same-day available.
- [Foreclosure Cleanouts](/foreclosure-clean-out/): REO and bank-owned property trash-outs with completion reports and before/after photos.
- [Storage Unit Cleanouts](/storage-unit-clean-out/): Clear delinquent or unwanted storage units fast. We handle removal and disposal.
- [Garage Cleanouts](/garage-clean-out/): Reclaim your garage — we remove everything you no longer need.
- [Hot Tub Removal](/hot-tub-removal/): Safe disassembly and full hauling of hot tubs, spas, and jacuzzis from any location.
- [Demolition](/light-demolition/): Interior and exterior demolition with haul-away: full kitchens, bathrooms, subfloors, sheds, decks, and fences. Larger projects by walk-through estimate.
- [Scrap Metal Removal](/scrap-metal-pickup/): Paid haul-away of appliances, pipe, siding, wire, shelving, and shop scrap, from $150. Junk Busters does not buy scrap on the spot. For large quantities of high-value metal, such as copper or aluminum, a split of the scrap value can be negotiated, paid only after certified scrap yard tickets show the weight and value. Steel and other low-value metal is paid removal only. Abandoned cars can be removed for a fee with a clean or rebuilt title in hand. If the title is missing, call first: a bill of sale, a signed and dated letter of surrender, and a copy of a state ID or driver's license are required. Junk Busters does not buy cars.
- [Property Manager Hub](/property-manager-hub/): Eviction cleanouts, foreclosure trash-outs, tear-outs, and move-out cleaning for property managers and REO agents.
- [Move-In/Move-Out Cleaning](/move-in-move-out-cleaning/): Vacancy cleaning for landlords, property managers, and homeowners between occupants.

## Service Areas
Junk Busters serves the full Nashville–Middle TN & Southern KY region. Every town and
county named on /areas-we-serve/ is in the coverage area; the pages below are the
hubs from which service is dispatched.
- [Nashville, TN](/junk-removal-nashville/): Davidson County plus Antioch, Bellevue, Donelson, Hermitage, Madison, Berry Hill, Old Hickory. Also covers Clarksville, Franklin TN, Brentwood, Spring Hill, Nolensville, Murfreesboro, Smyrna, La Vergne, Lebanon, Mt. Juliet, Ashland City, and Montgomery County.
- [Springfield, TN](/junk-removal-springfield-tn/): Robertson County — Coopertown, Adams, Orlinda.
- [White House, TN](/junk-removal-white-house-tn/): Sumner/Robertson border — Greenbrier, Millersville, Cottontown, Cedar Hill.
- [Portland, TN](/junk-removal-portland-tn/): Northern Sumner County — Mitchellville.
- [Gallatin, TN](/junk-removal-gallatin-tn/): Central Sumner County — Westmoreland, Bethpage.
- [Hendersonville, TN](/junk-removal-hendersonville-tn/): Southern Sumner County.
- [Goodlettsville, TN](/junk-removal-goodlettsville-tn/): North Davidson County — Ridgetop.
- [Franklin, KY](/junk-removal-franklin-ky/): Southern KY hub — Simpson, Logan, Warren, Allen Counties, plus Bowling Green, Russellville, Scottsville, Adairville, Auburn, Lewisburg, Alvaton, Smiths Grove, Oakland, Woodburn, Rockfield, Morgantown.

## Pricing
Full-service junk removal is volume-based and prorated: customers are only charged for the trailer space they fill, with a $150 minimum. Loads between the sizes below are prorated. No hidden fees, free estimates:
- Single item / minimum pickup (up to 2 cubic yards): $150
- 1/4 trailer (5 cubic yards): $265
- 1/2 trailer (10 cubic yards): $475
- 3/4 trailer (15 cubic yards): $675
- Full trailer (20 cubic yards): $875
- Mattresses and box springs: $150 for a single pickup, or $50 each when added to a load
- Sumner and Robertson County, TN customers get 10% off.
- Kentucky addresses have a $50 travel fee. Prices are otherwise the same.
- Bed bug items and biohazard cleanup cost more and are priced by the job.

Photos are the fastest way to get an estimate. A quote comes from an in-person walk-through.

Hot tub removal is usually $350 to $600. Swim spas, concrete pads, gazebos, and decks can cost more.

Biohazard cleanup covers animal feces and urine, blood, sewage, and needles, for an added charge: junk removal, contaminated floor removal, deep cleaning, and sanitizing. Paint, motor oil, and tires are also accepted.

Demolition is priced by estimate. As a guide: about $1,300 for a half day (4 hours) or $2,600 for a full day (8 hours), including taxes and fuel.

Estate and hoarder home cleanouts are priced by a free in-person walk-through. They can easily reach 40–60+ cubic yards and can run $2,000 or more.

Heavy construction debris (shingles, tile, concrete): a full trailer is 10 cubic yards at $875, plus $150 for each additional yard.

[See full pricing](/pricing/).

## Services Not Offered
Junk Busters does not buy scrap metal on the spot. It does not offer dumpster or dump trailer rental, recurring maid service, or regular house cleaning. It does not haul asbestos, gasoline, pesticides, pool chemicals, propane tanks, or car batteries, does not remove mold, and does not do electrical work (hot tubs must be disconnected before removal). Pickups are during the day, not after hours.

## Contact
- Phone: 615-881-2505
- Quote form: [Get a Free Estimate](/quote/)
- Address: Orlinda, TN (Robertson County) — serving 50-mile radius
- Hours: Monday through Friday, 6:30 AM to 4:30 PM. Closed Saturday and Sunday

## Common Questions This Business Answers
- How much does junk removal cost in Nashville?
- Who hauls away hoarder home contents in Middle Tennessee?
- How do I clear out an estate after a loved one passes?
- What happens to items after junk removal — do you donate?
- Can you remove a hot tub from a deck or backyard?
- How fast can you do an eviction cleanout in Clarksville TN?
- Who hauls away scrap metal in Middle Tennessee?
- What is the cheapest way to get rid of a storage unit full of junk?
- Who does foreclosure trash-outs in Nashville?
"""
    return HttpResponse(content, content_type='text/plain; charset=utf-8')


def indexnow_key(request):
    key = getattr(settings, 'INDEXNOW_KEY', '')
    return HttpResponse(key, content_type='text/plain')


def bing_site_auth(request):
    content = '<?xml version="1.0"?>\n<users>\n\t<user>286DF8435EB4CE62345F27FC390A5913</user>\n</users>'
    return HttpResponse(content, content_type='text/xml')


# ── Blog ───────────────────────────────────────────────────────────────────────

def blog_list(request):
    from .models import BlogPost
    posts = BlogPost.objects.filter(is_live=True)
    return render(request, 'website/blog_list.html', {'posts': posts})


def blog_detail(request, slug):
    from .models import BlogPost
    try:
        post = BlogPost.objects.get(slug=slug, is_live=True)
    except BlogPost.DoesNotExist:
        from django.http import Http404
        raise Http404
    return render(request, 'website/blog_detail.html', {'post': post})


# ── Utility ────────────────────────────────────────────────────────────────────

def health(request):
    return JsonResponse({'status': 'ok'})


def pricing(request):
    return render(request, 'website/pricing.html')


def faq(request):
    return render(request, 'website/faq.html')


# ── Gift Cards ──────────────────────────────────────────────────────────────────

def _gift_card_email_html(gift_card):
    """Branded HTML email body for gift card delivery."""
    msg_block = ''
    if gift_card.recipient_message:
        msg_block = f'<p style="font-style:italic;color:#475569;margin:0 0 20px;">&ldquo;{gift_card.recipient_message}&rdquo;</p>'
    return f"""
<!DOCTYPE html>
<html>
<head><meta charset="UTF-8"></head>
<body style="margin:0;padding:0;background:#f1f5f9;font-family:sans-serif;">
  <div style="max-width:560px;margin:40px auto;background:#fff;border-radius:12px;overflow:hidden;box-shadow:0 2px 16px rgba(0,0,0,0.08);">
    <div style="background:#0d1b2a;padding:32px 40px;text-align:center;">
      <div style="font-size:28px;font-weight:900;color:#fff;letter-spacing:-0.5px;">Junk<span style="color:#f5c842;">Busters</span></div>
      <div style="color:#90a4ae;font-size:13px;margin-top:4px;letter-spacing:2px;text-transform:uppercase;">Gift Card</div>
    </div>
    <div style="background:linear-gradient(135deg,#1e3a5f,#0d1b2a);padding:32px 40px;text-align:center;">
      <div style="color:rgba(255,255,255,0.7);font-size:14px;margin-bottom:8px;">Gift Card Value</div>
      <div style="font-size:64px;font-weight:900;color:#f5c842;line-height:1;">${gift_card.amount:.0f}</div>
    </div>
    <div style="padding:32px 40px;">
      <p style="margin:0 0 12px;color:#0d1b2a;font-size:16px;">Hi <strong>{gift_card.recipient_name}</strong>,</p>
      <p style="margin:0 0 20px;color:#475569;font-size:15px;line-height:1.6;"><strong>{gift_card.buyer_name}</strong> sent you a <strong>${gift_card.amount:.0f} Junk Busters gift card</strong> — good for junk removal, estate clean-outs, demolition, and more!</p>
      {msg_block}
      <div style="background:#f8fafc;border:2px dashed #e2e8f0;border-radius:10px;padding:20px;text-align:center;margin-bottom:24px;">
        <div style="font-size:12px;font-weight:700;color:#64748b;text-transform:uppercase;letter-spacing:1px;margin-bottom:8px;">Your Gift Card Code</div>
        <div style="font-size:28px;font-weight:900;color:#0d1b2a;letter-spacing:3px;font-family:monospace;">{gift_card.code}</div>
      </div>
      <p style="margin:0 0 8px;color:#475569;font-size:14px;">To redeem, simply mention this code when you book a service:</p>
      <ul style="margin:0 0 24px;padding-left:20px;color:#475569;font-size:14px;line-height:2;">
        <li>Call us at <a href="tel:6158812505" style="color:#0d1b2a;font-weight:700;">615-881-2505</a></li>
        <li>Book online at <a href="https://www.junkbustershauling.com" style="color:#0d1b2a;font-weight:700;">junkbustershauling.com</a></li>
      </ul>
      <a href="https://www.junkbustershauling.com/gift-card/check/" style="display:inline-block;background:#f5c842;color:#0d1b2a;font-weight:800;font-size:14px;padding:12px 24px;border-radius:8px;text-decoration:none;">Check Balance</a>
    </div>
    <div style="background:#f8fafc;padding:20px 40px;text-align:center;font-size:12px;color:#94a3b8;">
      Junk Busters LLC &nbsp;·&nbsp; 615-881-2505 &nbsp;·&nbsp; junkbustershauling.com<br>
      Serving Middle TN &amp; Southern KY
    </div>
  </div>
</body>
</html>
"""


def _send_gift_card_email(gift_card):
    """Send branded HTML gift card email to recipient via Resend."""
    subject = f'{gift_card.buyer_name} sent you a ${gift_card.amount:.0f} Junk Busters gift card!'
    text_body = (
        f'Hi {gift_card.recipient_name},\n\n'
        f'{gift_card.buyer_name} sent you a ${gift_card.amount:.0f} Junk Busters gift card!\n\n'
        f'Your code: {gift_card.code}\n\n'
        + (f'Their message: {gift_card.recipient_message}\n\n' if gift_card.recipient_message else '')
        + 'To redeem: mention your code when booking at junkbustershauling.com or call 615-881-2505.\n\n'
          'Check balance: https://www.junkbustershauling.com/gift-card/check/\n\n'
          '— Junk Busters LLC\n615-881-2505\njunkbustershauling.com'
    )
    msg = EmailMultiAlternatives(
        subject=subject,
        body=text_body,
        from_email=settings.DEFAULT_FROM_EMAIL,
        to=[gift_card.recipient_email],
    )
    msg.attach_alternative(_gift_card_email_html(gift_card), 'text/html')
    msg.send(fail_silently=True)


@require_http_methods(['GET', 'POST'])
def gift_card_purchase(request):
    error = None
    if request.method == 'POST':
        if request.POST.get('website_url', ''):
            return redirect('website:gift_card_success')

        buyer_name      = request.POST.get('buyer_name', '').strip()
        buyer_email     = request.POST.get('buyer_email', '').strip().lower()
        recipient_name  = request.POST.get('recipient_name', '').strip()
        recipient_email = request.POST.get('recipient_email', '').strip().lower()
        recipient_msg   = request.POST.get('recipient_message', '').strip()
        amount_str      = request.POST.get('amount', '').strip().replace('$', '').replace(',', '')

        if not all([buyer_name, buyer_email, recipient_name, recipient_email, amount_str]):
            error = 'Please fill in all required fields.'
        else:
            try:
                from decimal import Decimal
                amount = Decimal(amount_str)
                if amount < 10:
                    error = 'Minimum gift card amount is $10.'
                elif amount > 2000:
                    error = 'Maximum gift card amount is $2,000.'
            except Exception:
                error = 'Please enter a valid dollar amount.'

        if not error:
            try:
                import stripe
                stripe.api_key = settings.STRIPE_SECRET_KEY

                from .models import _generate_gift_card_code
                code = _generate_gift_card_code()
                gift_card = GiftCard.objects.create(
                    code=code,
                    amount=amount,
                    balance=amount,
                    buyer_name=buyer_name,
                    buyer_email=buyer_email,
                    recipient_name=recipient_name,
                    recipient_email=recipient_email,
                    recipient_message=recipient_msg,
                )

                session = stripe.checkout.Session.create(
                    payment_method_types=['card'],
                    line_items=[{
                        'price_data': {
                            'currency': 'usd',
                            'product_data': {
                                'name': f'Junk Busters Gift Card — ${amount:.0f}',
                                'description': f'For {recipient_name} ({recipient_email})',
                            },
                            'unit_amount': int(amount * 100),
                        },
                        'quantity': 1,
                    }],
                    mode='payment',
                    customer_email=buyer_email,
                    success_url=request.build_absolute_uri(f'/gift-card/success/?session_id={{CHECKOUT_SESSION_ID}}'),
                    cancel_url=request.build_absolute_uri('/gift-card/'),
                    metadata={'gift_card_code': code},
                )

                gift_card.stripe_session_id = session.id
                gift_card.save(update_fields=['stripe_session_id'])
                return redirect(session.url)

            except Exception:
                import logging
                logging.getLogger('website').exception('Gift card Stripe session creation failed')
                error = 'Payment setup failed. Please try again or call 615-881-2505.'

    return render(request, 'website/gift_card.html', {'error': error})


def gift_card_success(request):
    gift_card = None
    session_id = request.GET.get('session_id', '')
    if session_id:
        try:
            import stripe
            stripe.api_key = settings.STRIPE_SECRET_KEY
            session = stripe.checkout.Session.retrieve(session_id)
            code = session.metadata.get('gift_card_code', '')
            gift_card = GiftCard.objects.filter(code=code).first()
        except Exception:
            log.exception('gift_card_success: could not load Stripe session')
    return render(request, 'website/gift_card_success.html', {'gift_card': gift_card})


@csrf_exempt
@require_http_methods(['POST'])
def gift_card_webhook(request):
    import stripe
    stripe.api_key = settings.STRIPE_SECRET_KEY
    payload   = request.body
    sig       = request.META.get('HTTP_STRIPE_SIGNATURE', '')
    try:
        event = stripe.Webhook.construct_event(payload, sig, settings.STRIPE_WEBHOOK_SECRET)
    except (ValueError, stripe.error.SignatureVerificationError):
        return HttpResponse(status=400)

    if event['type'] == 'checkout.session.completed':
        session = event['data']['object']
        code = session.get('metadata', {}).get('gift_card_code', '')
        if code:
            try:
                gift_card = GiftCard.objects.get(code=code)
                gift_card.is_active = True
                gift_card.stripe_session_id = session['id']
                gift_card.save(update_fields=['is_active', 'stripe_session_id'])
                _send_gift_card_email(gift_card)
                # Notify owner
                send_owner = EmailMessage(
                    subject=f'Gift Card Purchased — {code} (${gift_card.amount:.0f})',
                    body=(
                        f'New gift card purchase!\n\n'
                        f'Code: {gift_card.code}\n'
                        f'Amount: ${gift_card.amount:.0f}\n'
                        f'Buyer: {gift_card.buyer_name} <{gift_card.buyer_email}>\n'
                        f'Recipient: {gift_card.recipient_name} <{gift_card.recipient_email}>\n'
                        + (f'Message: {gift_card.recipient_message}\n' if gift_card.recipient_message else '')
                    ),
                    from_email=settings.DEFAULT_FROM_EMAIL,
                    to=[settings.CONTACT_EMAIL],
                )
                send_owner.send(fail_silently=True)
            except GiftCard.DoesNotExist:
                pass

    return JsonResponse({'ok': True})


@require_http_methods(['GET', 'POST'])
def gift_card_check(request):
    result = None
    code   = ''
    if request.method == 'POST':
        code = request.POST.get('code', '').strip().upper()
        if code:
            try:
                result = GiftCard.objects.get(code=code)
            except GiftCard.DoesNotExist:
                result = 'not_found'
    return render(request, 'website/gift_card_check.html', {'result': result, 'code': code})
