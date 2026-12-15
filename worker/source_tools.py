"""Canonical source identities and readiness checks; no platform media scraping."""
import re
from urllib.parse import urlsplit


def canonical_pin(platform, raw):
    raw = str(raw).strip()
    if not raw:
        raise ValueError('Enter a profile or channel')
    if '://' in raw:
        u = urlsplit(raw)
        hosts = {'instagram': {'instagram.com', 'www.instagram.com'},
                 'youtube': {'youtube.com', 'www.youtube.com', 'm.youtube.com'}}
        if u.scheme != 'https' or u.hostname not in hosts.get(platform, set()) or u.username or u.password or u.port:
            raise ValueError('Use a valid HTTPS platform profile URL')
        raw = u.path.strip('/')
    if platform == 'instagram':
        handle = raw.split('/')[0].lstrip('@').lower()
        if not re.fullmatch(r'[a-z0-9._]{1,30}', handle) or handle in {'p','reel','reels','stories','explore','accounts'}:
            raise ValueError('Use an Instagram profile, not a reel link')
        return handle, 'https://www.instagram.com/'+handle+'/'
    if platform == 'youtube':
        if raw.startswith('channel/'):
            handle = '/'.join(raw.split('/')[:2])
            if not re.fullmatch(r'channel/UC[A-Za-z0-9_-]{22}', handle):
                raise ValueError('Invalid YouTube channel ID')
        else:
            handle = '@'+raw.split('/')[0].lstrip('@').lower()
            if not re.fullmatch(r'@[\w.-]{3,30}', handle) or handle in {'@watch','@shorts','@feed'}:
                raise ValueError('Use a YouTube channel handle')
        url = 'https://www.youtube.com/'+handle
        return url, url  # compatible with existing dashboard pin representation
    raise ValueError('Unsupported platform')


def ready_source(s):
    return s.get('rights') is True and bool(s.get('object_path') or (s.get('platform') == 'instagram' and s.get('media_id')))


def unique_sources(rows):
    return list({r['id']: r for r in rows}.values())


def calendar_capacity(jobs, cap=300):
    """Rolling backlog limit, not a lifetime publishing cap."""
    return max(0, cap - sum(j.get('status') != 'published' for j in jobs))
