"""Optional B2 archive for a job's audio and final render, independent of source records."""
from pathlib import Path
from hashlib import sha256
from . import tray

PREFIX = 'tray/generated/'


def is_generated(name):
    return str(name).startswith(PREFIX)


def archive(job_id, attempt, kind, path):
    """Keep the generated file private; use a stable per-attempt name to avoid duplicates."""
    if kind not in ('audio', 'final'):
        raise ValueError('Invalid generated media kind')
    path = Path(path)
    if not path.is_file() or not 0 < path.stat().st_size <= tray.MAX_FILE:
        raise ValueError('Generated media exceeds the tray file limit or is empty')
    digest = sha256()
    with path.open('rb') as f:
        for chunk in iter(lambda: f.read(1024*1024), b''):
            digest.update(chunk)
    name = f'{PREFIX}{int(job_id)}/{int(attempt)}-{kind}-{digest.hexdigest()[:20]}{".mp3" if kind == "audio" else ".mp4"}'
    existing = {f['name']: f for f in tray.files()}
    if name in existing:
        if existing[name]['size'] != path.stat().st_size:
            raise ValueError('Archive already exists with a different size; remove it before retrying')
        return name
    tray.upload_file(str(path), name, 'audio/mpeg' if kind == 'audio' else 'video/mp4')
    return name
