"""Original-content mode: a reference video gives only the TOPIC. Gemini writes a new script, Kokoro speaks it.
No audio, wording or footage from the reference is used."""
import os, json, urllib.request
from pathlib import Path
from .core import api, env

MODEL_URL = 'https://github.com/thewh1teagle/kokoro-onnx/releases/download/model-files-v1.0/'
CACHE = Path(os.getenv('KOKORO_DIR', Path.home()/'.cache'/'kokoro'))


def script(title):
    prompt = f'''Tum UNSEEN SACH (Hindi science Shorts channel) ke liye ORIGINAL narration likhte ho.
Topic idea (sirf topic, kisi doosre video ki script/wording copy mat karo): "{title}"
Rules: 40-55 second ki Hindi (Devanagari) narration, aasaan bhasha, pehli line mein zabardast hook (sawal ya chaunkaane wala fact),
6-9 chhote sentences, sirf pakke scientific facts (shak ho to mat likho), aakhri line ek yaad rehne wali baat.
Koi emoji, hashtag, stage direction ya English heading nahi. JSON do: {{"text": "..."}}'''
    model = os.getenv('GEMINI_MODEL', 'gemini-flash-latest')
    r = api('POST', f'https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent', headers={'x-goog-api-key': env('GEMINI_API_KEY')},
            json={'contents': [{'parts': [{'text': prompt}]}], 'generationConfig': {'responseMimeType': 'application/json', 'temperature': 0.9, 'thinkingConfig': {'thinkingBudget': 0}}}, timeout=150).json()
    raw = ''.join(p.get('text', '') for p in r['candidates'][0]['content']['parts'] if not p.get('thought'))
    try: d = json.loads(raw)
    except ValueError: d = raw
    while isinstance(d, list) and d: d = d[0]
    text = (d.get('text') or d.get('script') or next((v for v in d.values() if isinstance(v, str)), '')) if isinstance(d, dict) else str(d)
    text = text.strip()
    if not 80 <= len(text) <= 1400: raise ValueError('Script length out of range')
    return text


def speak(text, out_wav):
    import soundfile as sf
    from kokoro_onnx import Kokoro
    CACHE.mkdir(parents=True, exist_ok=True)
    for f in ('kokoro-v1.0.int8.onnx', 'voices-v1.0.bin'):
        if not (CACHE/f).exists(): urllib.request.urlretrieve(MODEL_URL+f, CACHE/f)
    k = Kokoro(str(CACHE/'kokoro-v1.0.int8.onnx'), str(CACHE/'voices-v1.0.bin'))
    samples, sr = k.create(text, voice=os.getenv('KOKORO_VOICE', 'hf_alpha'), speed=float(os.getenv('KOKORO_SPEED', '1.05')), lang='hi')
    sf.write(str(out_wav), samples, sr, format='WAV')


def make_audio(title, out_wav):
    speak(script(title), out_wav)
