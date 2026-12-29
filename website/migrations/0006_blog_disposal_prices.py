"""Make the disposal wording in the waste crisis post match /pricing/.

Approved by Christian. The original is kept as an unpublished copy of the post
(slug below) and the migration reverses to it. If the post was edited and any
expected passage is missing, nothing is changed and the reason is logged.
"""
import logging

from django.db import migrations

log = logging.getLogger(__name__)

SLUG = 'nashville-waste-crisis-junk-removal-costs'
BACKUP_SLUG = 'backup-nashville-waste-crisis-original'

CHANGES = [
    ('The extra mattress and box spring charges are something we pass through at cost on any relevant job.',
     'That is one reason mattresses and box springs have their own price with us: $150 for a single pickup, or $50 each when added to a load.'),
    ("These aren't Junk Busters fees — they're fees set by the county landfill that we pass through at cost:",
     'The county landfill sets those fees, and they are why some items have their own price on our <a href="/pricing/">pricing page</a>:'),
    ('<li><strong>Mattresses:</strong> $10–$20 each depending on county. All counties in our service area now charge a mattress disposal fee.</li>',
     '<li><strong>Mattresses:</strong> All counties in our service area now charge a mattress disposal fee. Our price is $150 for a single mattress pickup, or $50 each when added to a load.</li>'),
    ('including Sumner County (post-fire) and Williamson County ($20 each).</li>',
     'including Sumner County (post-fire) and Williamson County. Our price is the same as for a mattress.</li>'),
    ("<li><strong>Disposal fees passed through at cost</strong> — we don't markup landfill surcharges.</li>",
     '<li><strong>Set prices for special items</strong> — mattresses, box springs, and tires are listed on our <a href="/pricing/">pricing page</a>.</li>'),
]


def forward(apps, schema_editor):
    BlogPost = apps.get_model('website', 'BlogPost')
    post = BlogPost.objects.filter(slug=SLUG).first()
    if post is None:
        log.warning('blog price update: post %s not found, nothing changed', SLUG)
        return
    if all(new in post.body for _old, new in CHANGES):
        log.info('blog price update: already applied')
        return
    missing = [old[:50] for old, _new in CHANGES if post.body.count(old) != 1]
    if missing:
        log.error('blog price update: nothing changed, passages not found: %s', missing)
        return
    BlogPost.objects.get_or_create(slug=BACKUP_SLUG, defaults={
        'title': 'BACKUP (do not publish): ' + post.title[:170],
        'excerpt': post.excerpt, 'body': post.body, 'image_url': post.image_url,
        'published': post.published, 'is_live': False,
    })
    for old, new in CHANGES:
        post.body = post.body.replace(old, new)
    post.save(update_fields=['body'])
    log.warning('blog price update: %d passages changed in %s, original saved as %s', len(CHANGES), SLUG, BACKUP_SLUG)


def backward(apps, schema_editor):
    BlogPost = apps.get_model('website', 'BlogPost')
    backup = BlogPost.objects.filter(slug=BACKUP_SLUG).first()
    if backup:
        BlogPost.objects.filter(slug=SLUG).update(body=backup.body)
        backup.delete()


class Migration(migrations.Migration):

    dependencies = [('website', '0005_add_spam_fields')]

    operations = [migrations.RunPython(forward, backward)]
