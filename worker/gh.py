"""GitHub Actions entry point: `python -m worker.gh check` then `python -m worker.gh run`."""
import os, sys, json
from .service import needs_render, tick
if __name__=='__main__':
    cmd=sys.argv[1] if len(sys.argv)>1 else 'run'
    if cmd=='check':
        # Format check only (no values printed).
        from .core import env
        for k in ('TOKEN_ENCRYPTION_KEY','SUPABASE_SERVICE_ROLE_KEY','GOOGLE_CLIENT_SECRET','B2_APP_KEY'):
            try: v=env(k); print('secret',k,'len',len(v),'fernet_ok' if k=='TOKEN_ENCRYPTION_KEY' and __import__('cryptography.fernet',fromlist=['Fernet']).Fernet(v) else '')
            except Exception as e: print('secret',k,'INVALID',type(e).__name__)
        need=needs_render(); print('needs_render', need)
        out=os.getenv('GITHUB_OUTPUT')
        if out: open(out,'a').write(f'needs={"true" if need else "false"}\n')
    else:
        print(json.dumps(tick()))
