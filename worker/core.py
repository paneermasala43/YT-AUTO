import datetime as dt, re, os, json, requests, hashlib
from zoneinfo import ZoneInfo
UTC=dt.timezone.utc

def now(): return dt.datetime.now(UTC)
def iso(d): return d.astimezone(UTC).isoformat()
def parse(s): return dt.datetime.fromisoformat(s.replace('Z','+00:00'))
def env(k):
    v=(os.getenv(k) or '').strip()
    if not v: raise ValueError(f'Missing configuration: {k}')
    v=re.sub(r'^'+re.escape(k)+'=','',v.split()[0])  # drop notes after the value and a pasted 'NAME=' prefix
    return v.strip('"\'')

def validate_settings(s):
    daily=int(s['daily']); times=s['times']; ZoneInfo(s['timezone'])
    if not 1<=daily<=4: raise ValueError('1–4 videos per day')
    if not s.get('random_times') and (len(times)!=daily or len(set(times))!=daily): raise ValueError('Select 1–3 distinct times')
    for c in s.get('channels') or []:
        if not 1<=int(c.get('daily',1))<=4: raise ValueError('Har channel: 1–4 videos per day')
    for t in list(times)+list(s.get('window') or []):
        if not re.fullmatch(r'(?:[01]\d|2[0-3]):[0-5]\d',t): raise ValueError('Use HH:MM')
    if not 60<=int(s.get('lead_minutes',120))<=120: raise ValueError('Lead time 60–120 minutes (hourly cloud runner)')
    if not 1<=int(s.get('monthly_jobs',100))<=300: raise ValueError('Monthly attempt cap 1–300')
    if s.get('enabled') and (not s.get('channel') or type(s.get('made_for_kids')) is not bool or type(s.get('synthetic')) is not bool): raise ValueError('Confirm channel, audience and AI disclosure before enabling')
    if s.get('order') not in ('oldest','newest'): raise ValueError('Invalid order')
    return s

def channels_of(s):
    """Connected YouTube channels; legacy single-channel settings become one entry."""
    ch=[c for c in (s.get('channels') or []) if c.get('id')]
    if not ch: ch=[{'id':s.get('channel'),'name':s.get('channel_name',''),'handle':s.get('handle',''),'daily':int(s.get('daily',1)),'on':True}]
    return ch

def day_times(s,cid,day,n):
    """Fixed times, or a different random set every day per channel (stable once chosen, spaced apart)."""
    if not s.get('random_times'): return sorted(s['times'])[:n]
    import random; r=random.Random(f'{cid}|{day}'); a,b=s.get('window') or ['09:00','21:30']
    lo=int(a[:2])*60+int(a[3:]); hi=int(b[:2])*60+int(b[3:]); gap=min(150,(hi-lo)//max(n,1))
    for _ in range(300):
        xs=sorted(r.randrange(lo,hi+1) for _ in range(n))
        if all(y-x>=gap for x,y in zip(xs,xs[1:])): break
    return [f'{x//60:02d}:{x%60:02d}' for x in xs]

def calendar(sources, jobs, start, settings):
    tz=ZoneInfo(settings['timezone']); chans=[c for c in channels_of(settings) if c.get('on',True)]
    main=chans[0]['id'] if chans else None; used={j['source_id'] for j in jobs}; count={}; taken=set()
    for j in jobs:
        t=parse(j['publish_at']); taken.add(t); k=(j.get('target_channel') or main,t.astimezone(tz).date()); count[k]=count.get(k,0)+1
    assign=settings.get('assign') or {}
    pool=sorted((s for s in sources if s['id'] not in used and not (s.get('platform')=='tray' and not s.get('object_path'))),key=lambda s:(s.get('published_at') or s.get('created_at') or '',s['id']),reverse=settings.get('order')=='newest')
    result=[]; cutoff=now()+dt.timedelta(minutes=5); d=dt.date.fromisoformat(start)
    for _ in range(800):
        if not pool or not chans: break
        for c in chans:
            n=max(1,min(4,int(c.get('daily',1)))); have=count.get((c['id'],d),0)
            for t in day_times(settings,c['id'],d.isoformat(),n)[have:]:
                slot=dt.datetime.combine(d,dt.time.fromisoformat(t),tz)
                if slot<=cutoff or slot in taken: continue
                s=next((x for x in pool if assign.get(x['id']) in (None,c['id'])),None)
                if not s: break
                pool.remove(s); taken.add(slot); count[(c['id'],d)]=count.get((c['id'],d),0)+1
                result.append({'source_id':s['id'],'publish_at':iso(slot),'target_channel':c['id']})
        d+=dt.timedelta(days=1)
    return result

def api(method,url,**kw):
    kw.setdefault('timeout',45); import time
    for wait in (4,12,30,0):
        try: r=requests.request(method,url,**kw)
        except (requests.Timeout,requests.ConnectionError):
            # Gemini sometimes stalls: retry AI calls on timeout too (never media uploads).
            if not wait or 'generativelanguage' not in url: raise
            time.sleep(wait); continue
        # Retry transient provider overloads (idempotent reads and AI generation only; never media uploads).
        if r.status_code not in (429,500,502,503,504) or not wait or 'generativelanguage' not in url and method!='GET': break
        time.sleep(wait)
    if not r.ok: raise RuntimeError(f'Provider HTTP {r.status_code} ({url.split("/")[2]})')
    return r

class DB:
    def __init__(self): self.base=env('SUPABASE_URL').rstrip('/')+'/rest/v1/'; k=env('SUPABASE_SERVICE_ROLE_KEY'); self.h={'apikey':k,'Content-Type':'application/json',**({'Authorization':'Bearer '+k} if k.startswith('eyJ') else {})}
    def req(self,method,path,params=None,data=None,prefer='return=representation'):
        r=api(method,self.base+path,headers={**self.h,'Prefer':prefer},params=params,json=data); return r.json() if r.content else []
    def all(self,table,params=None):
        out=[]; offset=0
        while True:
            rows=self.req('GET',table,{**(params or {}),'limit':500,'offset':offset}); out.extend(rows)
            if len(rows)<500: return out
            offset+=len(rows)
    def settings(self): return self.req('GET','settings',{'id':'eq.1'})[0]['data']
    def update(self,id,**data): return self.req('PATCH','jobs',{'id':'eq.'+str(id)},{**data,'updated_at':iso(now())})
    def source(self,id): return self.req('GET','sources',{'id':'eq.'+id})[0]
    def creds(self,key):
        from cryptography.fernet import Fernet
        rows=self.req('GET','credentials',{'id':'eq.'+key}); return json.loads(Fernet(env('TOKEN_ENCRYPTION_KEY')).decrypt(rows[0]['value'].encode())) if rows else None
    def save_creds(self,key,value):
        from cryptography.fernet import Fernet
        token=Fernet(env('TOKEN_ENCRYPTION_KEY')).encrypt(json.dumps(value).encode()).decode(); self.req('POST','credentials',data={'id':key,'value':token},prefer='resolution=merge-duplicates,return=minimal')
