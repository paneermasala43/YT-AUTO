import os, datetime as dt, tempfile, secrets, logging, re
from pathlib import Path
from .core import DB, now, iso, parse, env, calendar, validate_settings
from .providers import youtube_import, instagram_import, source_file, oauth_start, oauth_finish, canva_export, youtube_upload, check_youtube, access, YT
from .render import extract,transcribe,director,render,check
from .core import api
from . import tray
from fastapi import FastAPI, Request, HTTPException
from fastapi.responses import PlainTextResponse, FileResponse
from zoneinfo import ZoneInfo
log=logging.getLogger(__name__)

def safe_error(e):
    if isinstance(e,(ValueError,RuntimeError)) and len(str(e))<220 and 'http://' not in str(e) and 'https://' not in str(e): return str(e)
    return type(e).__name__+'; see worker logs (credentials never printed)'

def tick(force_day=None):
    db=DB(); settings=db.settings();
    if force_day is None and settings.get('force_day'):
        force_day=settings.pop('force_day'); db.req('PATCH','settings',{'id':'eq.1'},{'data':settings})
    housekeeping(db,settings)
    if not settings.get('enabled'): return {'status':'paused'}
    return claim_and_render(db,settings,force_day)

def needs_render():
    # Cheap check used by GitHub Actions before installing FFmpeg.
    db=DB(); settings=db.settings(); housekeeping(db,settings)
    if not settings.get('enabled'): return False
    if settings.get('force_day'): return True
    horizon=iso(now()+dt.timedelta(minutes=int(settings.get('lead_minutes',45))))
    return bool(db.all('jobs',{'status':'in.(queued,retry)','publish_at':'lte.'+horizon,'retry_at':'lte.'+iso(now()),'select':'id','limit':'1'}))

def housekeeping(db,settings):
    # Expired running locks are held for review if upload might have started.
    for j in db.all('jobs',{'status':'eq.running','updated_at':'lt.'+iso(now()-dt.timedelta(minutes=45))}):
        db.update(j['id'],status='held' if j.get('upload_session') else ('retry' if j['attempts']<3 else 'failed'),error='Interrupted worker; review uncertain uploads',retry_at=iso(now()))
    for j in db.all('jobs',{'status':'eq.processing'}):
        try: check_youtube(db,j,settings)
        except Exception as e: db.update(j['id'],error=safe_error(e))
    # Scheduled private videos publish independently on YouTube; reflect status after deadline.
    for j in db.all('jobs',{'status':'eq.scheduled','publish_at':'lte.'+iso(now())}):
        try:
            rows=api('GET',YT+'videos',params={'part':'status','id':j['youtube_id']},headers={'Authorization':'Bearer '+access(db,'youtube')}).json()['items'];
            if rows and rows[0]['status']['privacyStatus']=='public': db.update(j['id'],status='published',stage='done',error=None)
            elif parse(j['publish_at'])<now()-dt.timedelta(hours=2): db.update(j['id'],status='held',error='Not public after scheduled time; check YouTube Studio')
        except Exception as e: db.update(j['id'],error=safe_error(e))
    # Mark missed deadlines rather than silently losing queued jobs.
    for j in db.all('jobs',{'status':'in.(queued,retry)','publish_at':'lte.'+iso(now()+dt.timedelta(minutes=5))}):
        db.update(j['id'],status='held',error='Missed production deadline; reschedule')
    for j in db.all('jobs',{'status':'eq.review','publish_at':'lte.'+iso(now()+dt.timedelta(minutes=5))}):
        db.update(j['id'],status='held',error='Not approved before publish time; video kept private')
    # Free Media Tray space once a video is safely on YouTube.
    if settings.get('tray_cleanup',True) and tray.enabled():
        done={j['source_id'] for j in db.all('jobs',{'status':'in.(scheduled,published)','select':'source_id'})}
        for s in db.all('sources',{'platform':'eq.tray','object_path':'like.b2:*'}):
            if s['id'] in done:
                try: tray.delete(s['object_path'][3:]); db.req('PATCH','sources',{'id':'eq.'+s['id']},{'object_path':None})
                except Exception as e: log.warning('tray cleanup: %s',safe_error(e))

def claim_and_render(db,settings,force_day=None):
    validate_settings(settings)
    # One run per scheduler tick; explicit day action requests one due future job, then cron continues.
    jobs=db.req('POST','rpc/claim_job',data={'lead':settings['lead_minutes'],'cap':settings['monthly_jobs'],'force_day':force_day,'tz':settings['timezone']});
    if not jobs: return {'status':'idle'}
    j=jobs[0]; id=j['id']; s=db.source(j['source_id'])
    try:
        with tempfile.TemporaryDirectory(prefix='shorts-') as td:
            p=Path(td); src=p/'source'; audio=p/'audio.mp3'; video=p/'render.mp4'; final=video
            source_file(s,src); extract(src,audio); db.update(id,stage='director'); transcript=transcribe(audio); plan=director(transcript); db.update(id,stage='render',title=plan['title'],description=plan['description']); render(audio,transcript,plan,video,settings.get('channel_name','Daily Wisdom'))
            if settings.get('canva'):
                db.update(id,stage='canva'); final=p/'canva.mp4'; design=canva_export(db,video,final); check(final,video); db.update(id,history=[{'canva_design':design}])
            fresh=db.settings()
            if not fresh.get('enabled') or fresh['channel']!=settings['channel']: raise ValueError('Paused or channel changed before upload')
            youtube_upload(db,j,fresh,final,plan['title'],plan['description'])
        return {'status':'processing','job':id}
    except Exception as e:
        current=db.req('GET','jobs',{'id':'eq.'+str(id)})[0]
        if current['status']=='processing': return {'status':'processing','job':id}
        db.update(id,status='held' if current.get('upload_session') else ('retry' if j['attempts']<3 else 'failed'),error=safe_error(e),retry_at=iso(now()+dt.timedelta(minutes=10))); return {'status':'failed','job':id}

def dispatch(body,spawn):
    db=DB(); op=body.get('op'); settings=db.settings()
    if op=='state':
        return {'settings':settings,'sources':db.all('sources',{'order':'published_at.asc.nullslast'}),'jobs':db.all('jobs',{'select':'id,source_id,publish_at,status,stage,attempts,youtube_id,title,description,error,history','order':'publish_at.asc'}),'connections':{p:bool(db.creds(p)) for p in ('youtube','canva')}}
    if op=='settings':
        incoming=body['settings']; allowed={'daily','times','timezone','lead_minutes','canva','monthly_jobs','made_for_kids','synthetic','order','enabled','review','tray_cleanup'}; settings.update({k:v for k,v in incoming.items() if k in allowed}); validate_settings(settings)
        if settings.get('enabled') and not db.creds('youtube'): raise ValueError('Connect YouTube first')
        if settings.get('canva') and not db.creds('canva'): raise ValueError('Connect Canva first')
        db.req('PATCH','settings',{'id':'eq.1'},{'data':settings}); return {'ok':True}
    if op=='import':
        if body.get('platform') not in ('youtube','instagram'): raise ValueError('Unsupported platform')
        rows=(youtube_import if body['platform']=='youtube' else instagram_import)(body['url']);
        if rows: db.req('POST','sources',data=rows,prefer='resolution=ignore-duplicates,return=minimal')
        return {'count':len(rows)}
    if op=='rights':
        if body.get('rights') is not True: raise ValueError('Explicit rights confirmation required')
        s=db.source(body['id']); path=str(body.get('object_path','')).strip();
        if s['platform']=='youtube' and not path: raise ValueError('Provide original file path in private originals bucket')
        if path and (path.startswith('/') or '..' in path.split('/')): raise ValueError('Invalid storage path')
        db.req('PATCH','sources',{'id':'eq.'+s['id']},{'rights':True,**({'object_path':path} if path else {})}); return {'ok':True}
    if op=='calendar':
        rows=calendar(db.all('sources'),db.all('jobs'),body['start'],settings)
        if rows: db.req('POST','jobs',data=rows,prefer='resolution=ignore-duplicates,return=minimal')
        return {'count':len(rows)}
    if op=='reschedule':
        job=db.req('GET','jobs',{'id':'eq.'+str(int(body['id']))})[0]; when=parse(body['publish_at']); tz=ZoneInfo(settings['timezone']);
        if when<=now()+dt.timedelta(minutes=5): raise ValueError('Choose a future time')
        if job['status'] not in ('queued','retry','failed','scheduled','held'): raise ValueError('Cannot reschedule a running or published job')
        peers=[j for j in db.all('jobs') if j['id']!=job['id'] and parse(j['publish_at']).astimezone(tz).date()==when.astimezone(tz).date()]
        if len(peers)>=settings['daily'] or any(parse(j['publish_at'])==when for j in peers): raise ValueError('Daily limit or time collision')
        if job.get('upload_session'): raise ValueError('Resolve uncertain upload in YouTube Studio first')
        if job['attempts']>=3 and not job.get('youtube_id'): raise ValueError('Retry limit reached; review worker logs before manual reset')
        if job.get('youtube_id'):
            if job.get('target_channel')!=settings.get('channel'): raise ValueError('Connected channel changed')
            if not settings.get('enabled'): raise ValueError('Enable scheduling first')
            api('PUT',YT+'videos',params={'part':'status'},headers={'Authorization':'Bearer '+access(db,'youtube')},json={'id':job['youtube_id'],'status':{'privacyStatus':'private','publishAt':iso(when),'selfDeclaredMadeForKids':settings['made_for_kids'],'containsSyntheticMedia':settings['synthetic']}}); db.update(job['id'],publish_at=iso(when),status='scheduled',error=None)
        else: db.update(job['id'],publish_at=iso(when),status='queued',retry_at=iso(now()),error=None)
        return {'ok':True}
    if op=='approve':
        j=db.req('GET','jobs',{'id':'eq.'+str(int(body['id']))})[0]
        if j['status']!='review': raise ValueError('Only videos waiting for approval')
        db.update(j['id'],status='processing',history=(j.get('history') or [])+[{'approved':iso(now())}],error=None); return {'ok':True,'message':'Approved; it will be scheduled on the next run.'}
    if op=='tray':
        if not tray.enabled(): return {'configured':False,'files':[],'used':0,'limit':tray.LIMIT}
        f=tray.files(); return {'configured':True,'files':f,'used':sum(x['size'] for x in f),'limit':tray.LIMIT}
    if op=='tray_slots':
        items=body.get('files') or []
        if not isinstance(items,list) or not 0<len(items)<=50: raise ValueError('Choose 1-50 files')
        return {'slots':tray.upload_slots(items,env('OAUTH_BASE_URL').rstrip('/'))}
    if op=='tray_add':
        if body.get('rights') is not True: raise ValueError('Confirm you own or have permission for this media')
        known={f['name'] for f in tray.files()}; base=now(); rows=[]
        for i,x in enumerate(body.get('items') or []):
            name=str(x.get('name',''))
            if name not in known: raise ValueError('File not found in tray: upload again')
            rows.append({'id':tray.source_id(name),'platform':'tray','title':str(x.get('title') or name.rsplit('/',1)[-1])[:200],'url':'','object_path':'b2:'+name,'rights':True,'published_at':iso(base+dt.timedelta(seconds=i))})
        if rows: db.req('POST','sources',data=rows,prefer='resolution=ignore-duplicates,return=minimal')
        return {'count':len(rows),'message':f'{len(rows)} file(s) added to library. Build calendar to schedule.'}
    if op=='tray_delete':
        name=str(body.get('name','')); sid=tray.source_id(name)
        if db.all('jobs',{'source_id':'eq.'+sid,'status':'in.(queued,retry,running,review,processing)','select':'id'}): raise ValueError('File is scheduled; reschedule or wait until it is uploaded')
        tray.delete(name); db.req('PATCH','sources',{'id':'eq.'+sid},{'object_path':None,'rights':False}); return {'ok':True,'message':'Deleted from tray'}
    if op=='connect': return {'url':oauth_start(db,body['provider'])}
    if op=='run_day':
        day=dt.date.fromisoformat(body['day']).isoformat(); settings['force_day']=day; db.req('PATCH','settings',{'id':'eq.1'},{'data':settings}); return {'ok':True,'message':'Queued: the next hourly cloud run renders this day first.'}
    if op=='reconcile':
        j=db.req('GET','jobs',{'id':'eq.'+str(int(body['id']))})[0]; vid=body['youtube_id'];
        if j['status']!='held' or not re.fullmatch(r'[A-Za-z0-9_-]{11}',vid): raise ValueError('Only held job and valid YouTube video ID')
        items=api('GET',YT+'videos',params={'part':'snippet,status','id':vid},headers={'Authorization':'Bearer '+access(db,'youtube')}).json()['items'];
        if not items or items[0]['snippet']['channelId']!=settings['channel'] or items[0]['status']['privacyStatus']!='private': raise ValueError('Expected private video on connected channel')
        db.update(j['id'],youtube_id=vid,target_channel=settings['channel'],upload_session=None,status='processing',error=None); return {'ok':True}
    raise ValueError('Unknown operation')

PUBLIC=Path(os.getenv('PUBLIC_DIR','/root/public'))
def make_api(spawn=None):
    app=FastAPI(docs_url=None,redoc_url=None,openapi_url=None)
    sec={'X-Content-Type-Options':'nosniff','Referrer-Policy':'no-referrer','X-Frame-Options':'DENY','Cache-Control':'no-store'}
    def guarded(body,request,keys):
        got=request.headers.get('Authorization','')
        if not any(k and secrets.compare_digest(got,'Bearer '+k) for k in keys): raise HTTPException(401,'Unauthorized')
        try: return dispatch(body,spawn)
        except Exception as e: raise HTTPException(400,safe_error(e))
    @app.post('/')
    def endpoint(body:dict,request:Request): return guarded(body,request,[env('WORKER_KEY')])
    @app.post('/api/proxy')
    def proxy(body:dict,request:Request): return guarded(body,request,[os.getenv('ADMIN_KEY') or env('WORKER_KEY')])
    @app.get('/')
    def index(): return FileResponse(PUBLIC/'index.html',headers=sec)
    @app.get('/{name}')
    def static(name:str):
        if name not in ('app.js','style.css','privacy.html'): raise HTTPException(404)
        return FileResponse(PUBLIC/name,headers=sec)
    @app.get('/oauth/{provider}')
    def callback(provider:str,state:str='',code:str='',error:str=''):
        if provider not in ('youtube','canva') or error or not state or not code: return PlainTextResponse('Authorization cancelled or invalid.',status_code=400)
        try: oauth_finish(DB(),provider,state,code); return PlainTextResponse('Connected. Close this tab and refresh your dashboard.')
        except Exception as e: return PlainTextResponse(safe_error(e),status_code=400)
    return app
