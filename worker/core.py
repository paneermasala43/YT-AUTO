import datetime as dt, re, os, json, requests, hashlib
from zoneinfo import ZoneInfo
UTC=dt.timezone.utc

def now(): return dt.datetime.now(UTC)
def iso(d): return d.astimezone(UTC).isoformat()
def parse(s): return dt.datetime.fromisoformat(s.replace('Z','+00:00'))
def env(k):
    v=(os.getenv(k) or '').strip()
    if not v: raise ValueError(f'Missing configuration: {k}')
    v=v.split()[0].strip('"\'')  # secrets never contain spaces; drops notes/quotes pasted with the value
    return re.sub(r'^'+re.escape(k)+'=','',v)  # tolerate 'NAME=value' pasted as the value

def validate_settings(s):
    daily=int(s['daily']); times=s['times']; ZoneInfo(s['timezone'])
    if not 1<=daily<=3 or len(times)!=daily or len(set(times))!=daily: raise ValueError('Select 1–3 distinct times')
    for t in times:
        if not re.fullmatch(r'(?:[01]\d|2[0-3]):[0-5]\d',t): raise ValueError('Use HH:MM')
    if not 60<=int(s.get('lead_minutes',120))<=120: raise ValueError('Lead time 60–120 minutes (hourly cloud runner)')
    if not 1<=int(s.get('monthly_jobs',100))<=110: raise ValueError('Monthly attempt cap 1–110')
    if s.get('enabled') and (not s.get('channel') or type(s.get('made_for_kids')) is not bool or type(s.get('synthetic')) is not bool): raise ValueError('Confirm channel, audience and AI disclosure before enabling')
    if s.get('order') not in ('oldest','newest'): raise ValueError('Invalid order')
    return s

def calendar(sources, jobs, start, settings):
    tz=ZoneInfo(settings['timezone']); d=dt.date.fromisoformat(start); occupied={parse(j['publish_at']).astimezone(tz) for j in jobs}; used={j['source_id'] for j in jobs}
    per_day={}
    for x in occupied: per_day[x.date()]=per_day.get(x.date(),0)+1
    ordered=sorted((s for s in sources if s['id'] not in used and not (s.get('platform')=='tray' and not s.get('object_path'))),key=lambda s:(s.get('published_at') or s.get('created_at') or '',s['id']),reverse=settings.get('order')=='newest')
    result=[]; cutoff=now()+dt.timedelta(minutes=5)
    for s in ordered:
        while True:
            options=[dt.datetime.combine(d,dt.time.fromisoformat(t),tz) for t in sorted(settings['times'])]
            free=[x for x in options if x not in occupied and x>cutoff and per_day.get(d,0)<settings['daily']]
            if free: break
            d+=dt.timedelta(days=1)
        slot=free[0]; occupied.add(slot); per_day[d]=per_day.get(d,0)+1
        result.append({'source_id':s['id'],'publish_at':iso(slot)})
    return result

def api(method,url,**kw):
    kw.setdefault('timeout',45); import time
    for wait in (4,12,30,0):
        r=requests.request(method,url,**kw)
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
