"""Preserve authorized narration timing, pitch, stereo and pauses; no cleanup filters."""
import json
import subprocess
from pathlib import Path


def duration(path):
    data = json.loads(subprocess.check_output(['ffprobe','-v','error','-show_streams','-show_format','-of','json',str(path)], timeout=30))
    streams = [s for s in data['streams'] if s.get('codec_type') == 'audio']
    if not streams:
        raise ValueError('Source has no audio track')
    raw = streams[0].get('duration')
    if raw in (None, '', 'N/A'): raw = data.get('format', {}).get('duration')
    if raw in (None, '', 'N/A'): raise ValueError('Unable to determine audio duration')
    seconds = float(raw)
    if not 0 < seconds < 86400:
        raise ValueError('Invalid audio duration')
    return seconds


def extract_original(src, dst, max_seconds=177):
    seconds = duration(src)
    if seconds > max_seconds + .05:
        raise ValueError(f'Original audio exceeds {max_seconds}s; choose an authorized shorter clip before rendering')
    dst = Path(dst)
    tmp = dst.with_name(dst.stem+'.partial.mp3')
    try:
        subprocess.run(['ffmpeg','-nostdin','-hide_banner','-loglevel','error','-y','-i',str(src),'-map','0:a:0','-vn','-c:a','libmp3lame','-b:a','192k',str(tmp)],check=True,timeout=480)
        if abs(duration(tmp)-seconds) > .15:
            raise ValueError('Audio timing changed unexpectedly')
        tmp.replace(dst)
    finally:
        tmp.unlink(missing_ok=True)
    return dst
