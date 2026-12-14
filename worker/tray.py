# Media Tray: owner's own/licensed audio & video kept in a private Backblaze B2 bucket (10 GB free tier).
# Browser uploads straight to B2 with a short-lived upload token, so nothing is stored on the owner's device.
import os, re, time, secrets, hashlib
from urllib.parse import quote
from .core import api, env

LIMIT = 10 * 1024**3          # B2 free storage
MAX_FILE = 180_000_000        # matches the render worker's input limit
PREFIX = 'tray/'
EXT = ('.mp3', '.m4a', '.wav', '.aac', '.ogg', '.mp4', '.mov', '.webm')
_auth = {}

def _env_creds():
    v = [(os.getenv(k, '').split() or [''])[0] for k in ('B2_KEY_ID', 'B2_APP_KEY', 'B2_BUCKET')]
    return dict(zip(('id', 'key', 'bucket'), v)) if all(v) else None
def creds():
    # Encrypted copy in Supabase (written by the dashboard host) wins, so runners need no separate B2 secret.
    try:
        from .core import DB
        c = DB().creds('b2')
        if c: return c
    except Exception: pass
    return _env_creds()
def sync_creds(db):
    c = _env_creds()
    if c and db.creds('b2') != c: db.save_creds('b2', c)
def enabled(): return bool(creds())

def auth():
    if _auth.get('exp', 0) > time.time(): return _auth
    c = creds()
    if not c: raise ValueError('Media Tray not configured (B2 keys missing)')
    r = api('GET', 'https://api.backblazeb2.com/b2api/v3/b2_authorize_account', auth=(c['id'], c['key'])).json()
    s = r['apiInfo']['storageApi']; name = c['bucket']
    bid = next((b.get('id') for b in (s.get('allowed') or {}).get('buckets') or [] if b and b.get('name') == name), None)
    if not bid:
        rows = b2('b2_list_buckets', {'accountId': r['accountId'], 'bucketName': name}, r['authorizationToken'], s['apiUrl'])['buckets']
        if not rows: raise ValueError('B2 bucket not found: check B2_BUCKET')
        bid = rows[0]['bucketId']
    _auth.update(token=r['authorizationToken'], api=s['apiUrl'], dl=s['downloadUrl'], account=r['accountId'], bucket=bid, name=name, exp=time.time() + 20 * 3600)
    return _auth

def b2(call, body, token=None, base=None):
    a = None if token else auth()
    return api('POST', (base or a['api']) + '/b2api/v3/' + call, headers={'Authorization': token or a['token']}, json=body).json()

def files():
    a = auth(); out = []; start = None
    while True:
        r = b2('b2_list_file_names', {'bucketId': a['bucket'], 'prefix': PREFIX, 'maxFileCount': 1000, **({'startFileName': start} if start else {})})
        out += [{'name': f['fileName'], 'size': f['contentLength'], 'uploaded': f['uploadTimestamp']} for f in r['files'] if f['action'] == 'upload']
        start = r.get('nextFileName')
        if not start: return out

def usage(): return sum(f['size'] for f in files())

def ensure_cors(origin):
    # Browser uploads need a CORS rule on the bucket; set once, only for the dashboard origin.
    a = auth(); rule = {'corsRuleName': 'dashboardUpload', 'allowedOrigins': [origin], 'allowedOperations': ['b2_upload_file'],
                        'allowedHeaders': ['authorization', 'content-type', 'x-bz-file-name', 'x-bz-content-sha1'], 'exposeHeaders': [], 'maxAgeSeconds': 3600}
    try: b2('b2_update_bucket', {'accountId': a['account'], 'bucketId': a['bucket'], 'corsRules': [rule]})
    except RuntimeError: raise ValueError('B2 key cannot set CORS: create the key with "All buckets" Read and Write access')

def safe_name(name):
    base, dot, ext = name.rpartition('.')
    ext = ('.' + ext.lower()) if dot else ''
    if ext not in EXT: raise ValueError('Only audio/video files: ' + ', '.join(EXT))
    stem = re.sub(r'[^A-Za-z0-9_-]+', '-', base).strip('-')[:60] or 'media'
    return PREFIX + time.strftime('%Y%m%d-%H%M%S') + '-' + secrets.token_hex(3) + '-' + stem + ext

def upload_slots(items, origin):
    if not enabled(): raise ValueError('Media Tray not configured (B2 keys missing)')
    total = sum(int(i.get('size') or 0) for i in items)
    if any(int(i.get('size') or 0) > MAX_FILE for i in items): raise ValueError('Each file must be under 180 MB')
    if usage() + total > LIMIT: raise ValueError('Tray full: 10 GB limit. Delete used files first.')
    ensure_cors(origin); a = auth(); slots = []
    for i in items:
        u = b2('b2_get_upload_url', {'bucketId': a['bucket']})
        slots.append({'name': safe_name(str(i.get('name', ''))), 'url': u['uploadUrl'], 'token': u['authorizationToken']})
    return slots

def download_to(name, path, download):
    if not name.startswith(PREFIX) or '..' in name: raise ValueError('Invalid tray path')
    a = auth(); download(a['dl'] + '/file/' + quote(a['name']) + '/' + quote(name, safe='/'), path, {'Authorization': a['token']})

def delete(name):
    if not name.startswith(PREFIX) or '..' in name: raise ValueError('Invalid tray path')
    a = auth(); r = b2('b2_list_file_versions', {'bucketId': a['bucket'], 'startFileName': name, 'prefix': name, 'maxFileCount': 100})
    for v in r['files']:
        if v['fileName'] == name: b2('b2_delete_file_version', {'fileName': name, 'fileId': v['fileId']})

def source_id(name): return 'tray:' + hashlib.sha256(name.encode()).hexdigest()[:24]

def upload_file(path, name, content_type='b2/x-auto'):
    """Server-side upload (used by authorized URL/API imports)."""
    import os as _os, requests
    a = auth(); u = b2('b2_get_upload_url', {'bucketId': a['bucket']}); size = _os.path.getsize(path)
    if usage() + size > LIMIT: raise ValueError('Tray full: 10 GB limit')
    with open(path, 'rb') as f:
        r = requests.post(u['uploadUrl'], headers={'Authorization': u['authorizationToken'], 'X-Bz-File-Name': quote(name, safe='/'), 'Content-Type': content_type, 'X-Bz-Content-Sha1': 'do_not_verify', 'Content-Length': str(size)}, data=f, timeout=(15, 300))
    if not r.ok: raise RuntimeError('B2 upload failed: HTTP ' + str(r.status_code))
    return name

def link(name, seconds=3600):
    """Short-lived private preview URL for the dashboard."""
    if not name.startswith(PREFIX) or '..' in name: raise ValueError('Invalid tray path')
    a = auth(); t = b2('b2_get_download_authorization', {'bucketId': a['bucket'], 'fileNamePrefix': name, 'validDurationInSeconds': seconds})['authorizationToken']
    return a['dl'] + '/file/' + quote(a['name']) + '/' + quote(name, safe='/') + '?Authorization=' + quote(t)
