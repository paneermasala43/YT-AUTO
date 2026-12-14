"""GitHub Actions entry point: `python -m worker.gh check` then `python -m worker.gh run`."""
import os, sys, json
from .service import needs_render, tick
if __name__=='__main__':
    cmd=sys.argv[1] if len(sys.argv)>1 else 'run'
    if cmd=='check':
        need=needs_render(); print('needs_render', need)
        out=os.getenv('GITHUB_OUTPUT')
        if out: open(out,'a').write(f'needs={"true" if need else "false"}\n')
    else:
        print(json.dumps(tick()))
