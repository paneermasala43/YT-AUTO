from pathlib import Path
import tempfile
from worker.render import run,render,check
with tempfile.TemporaryDirectory() as d:
    p=Path(d); audio=p/'audio.mp3'; video=p/'out.mp4'
    run('-f','lavfi','-i','sine=frequency=440:duration=3','-ac','1',audio)
    transcript={'text':'शांति और धैर्य। A quiet mind.','segments':[{'start':0,'end':1.5,'text':'शांति और धैर्य।'},{'start':1.5,'end':3,'text':'A quiet mind.'}]}
    plan={'hook':'शांति','scenes':{0:'guru',1:'river'}}
    render(audio,transcript,plan,video,'Sample channel'); print('Rendered:',check(video),'seconds',video.stat().st_size,'bytes')
