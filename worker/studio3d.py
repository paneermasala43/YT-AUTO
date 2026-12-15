"""3D Studio bridge: director JSON -> compact 3D plan -> studio3d/index.html via render.mjs (headless Chrome) -> MP4.
Deterministic frames, no per-frame AI. Original audio is muxed unchanged in length."""
import json, os, shutil, subprocess, uuid
from pathlib import Path
from .science import words_of

ROOT = Path(__file__).resolve().parent.parent/'studio3d'
END = 2.5
# Director animation types -> 3D views available in the studio (more views are added to index.html over time).
VIEW = {'anatomy':'body','heart':'heart','lungs':'chest','skeleton':'chest','organs':'chest','muscle':'body','medical':'heart',
        'cell':'vessels','microbe':'vessels','micro':'vessels','digestive':'chest','brain':'body','skin':'body','process':'vessels'}
FLOW = ['body','chest','heart','vessels','orbit']

def supported(plan, segments):
    kinds = [(plan['scenes'].get(i) or {}).get('kind') if isinstance(plan['scenes'].get(i), dict) else plan['scenes'].get(i) for i in range(len(segments))]
    return bool(kinds) and sum(k in VIEW for k in kinds) >= .6*len(kinds)

def build(transcript, plan, duration, handle, dp=None):
    segs = transcript['segments']; shots = []; prev = 0.0; last = None
    for i, s in enumerate(segs):
        sc = plan['scenes'].get(i) or {}; kind = sc.get('kind') if isinstance(sc, dict) else sc
        view = VIEW.get(kind, 'orbit')
        if i == 0: view = 'body'
        elif view == last and view != 'vessels': view = FLOW[(FLOW.index(view)+1) % len(FLOW)]   # keep the camera travelling
        end = duration if i == len(segs)-1 else min(duration, float(segs[i+1]['start']))
        if end-prev < .5 and shots: shots[-1]['t1'] = end; prev = end; continue
        shots.append({'t0': round(prev, 3), 't1': round(end, 3), 'view': view, 'label': (sc.get('label') if isinstance(sc, dict) else '') or ''})
        prev, last = end, view
        if prev >= duration: break
    shots[-1]['t1'] = duration+END
    return {'duration': round(duration+END, 3), 'end': round(duration, 3), 'handle': handle, 'hook': plan.get('hook', ''), 'bpm': 72,
            'words': [[round(a, 3), round(b, 3), w] for a, b, w in words_of(segs, transcript.get('words'))], 'shots': shots, 'dp': 'dp.jpg' if dp else None}

def render(audio, transcript, plan, output, handle='unseensachh', dp=None, duration=None, fps=30):
    duration = min(177-END, duration or float(transcript['segments'][-1]['end']))
    job = 'plans/'+uuid.uuid4().hex[:10]; folder = ROOT/job; folder.mkdir(parents=True, exist_ok=True)
    try:
        if dp: shutil.copy(dp, folder/'dp.jpg')
        p = build(transcript, plan, duration, handle, dp)
        if p['dp']: p['dp'] = job+'/dp.jpg'
        (folder/'plan.json').write_text(json.dumps(p, ensure_ascii=False), encoding='utf-8')
        cmd = ['node', str(ROOT/'render.mjs'), str(ROOT/'index.html'), '--out', str(Path(output).resolve()), '--width', '1080', '--height', '1920',
               '--fps', str(fps), '--duration', f"{p['duration']:.2f}", '--audio', str(Path(audio).resolve()), '--query', 'plan='+job+'/plan.json',
               '--workers', os.getenv('STUDIO3D_WORKERS', '4'), '--crf', '20']
        r = subprocess.run(cmd, capture_output=True, text=True, timeout=int(os.getenv('STUDIO3D_TIMEOUT', '2400')))
        if r.returncode != 0: raise ValueError('3D render failed: '+(r.stderr or r.stdout)[-400:])
        p['dp'] = None; return p
    finally: shutil.rmtree(folder, ignore_errors=True)
