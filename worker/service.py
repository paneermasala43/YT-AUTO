import os, datetime as dt, tempfile, secrets, logging, re
from pathlib import Path
from .core import DB, now, iso, parse, env, calendar, validate_settings, channels_of
from .providers import youtube_import, instagram_import, ig_discovery, fetch_media, graph, source_file, oauth_start, oauth_finish, canva_export, youtube_upload, check_youtube, access, ykey, YT
from .render import extract,transcribe,director,render,check
from .core import api
from . import tray, studio3d
from .source_tools import canonical_pin, ready_source, unique_sources, calendar_capacity
from .original_audio import extract_original, duration as audio_duration
from .job_media import archive, is_generated
from fastapi import FastAPI, Request, HTTPException
from fastapi.responses import PlainTextResponse, FileResponse
from zoneinfo import ZoneInfo
log=logging.getLogger(__name__); logging.basicConfig(level=logging.INFO)

def safe_error(e):
    if isinstance(e,(ValueError,RuntimeError)) and len(str(e))<220 and 'http://' not in str(e) and 'https://' not in str(e): return str(e)
    return type(e).__name__+'; see worker logs (credentials never printed)'

def tick(force_day=None):
    db=DB(); settings=db.settings();
    if force_day is None and settings.get('force_day'):
        # Another run is still rendering: keep the "make this day" request for the next run.
        if db.all('jobs',{'status':'eq.running','select':'id','limit':'1'}): return {'status':'busy'}
        force_day=settings.pop('force_day'); db.req('PATCH','settings',{'id':'eq.1'},{'data':settings})
    housekeeping(db,settings)
    if not settings.get('enabled'): return {'status':'paused'}
    import time; t0=time.time(); runs=[]
    # "Is din ke sab banao": keep rendering the day's due jobs in one cloud run (bounded by time and count).
    for _ in range(int(os.getenv('MAX_PER_RUN','3'))):
        r=claim_and_render(db,settings,force_day); runs.append(r)
        if r.get('status')=='idle' or time.time()-t0>int(os.getenv('RUN_BUDGET_S','3600')): break
        settings=db.settings()
        if not settings.get('enabled'): break
        if settings.get('force_day') and settings['force_day']!=force_day:
            force_day=settings.pop('force_day'); db.req('PATCH','settings',{'id':'eq.1'},{'data':settings})
    return runs[0] if len(runs)==1 else {'status':'batch','runs':runs}

def gh_dispatch():
    """Start the GitHub Actions render now (instead of waiting for the hourly cron). Needs GITHUB_DISPATCH_TOKEN."""
    tok=(os.getenv('GITHUB_DISPATCH_TOKEN') or '').split()
    if not tok or tok[0]=='unset': return False
    repo=os.getenv('GITHUB_REPO','paneermasala43/YT-AUTO')
    try: api('POST',f'https://api.github.com/repos/{repo}/actions/workflows/autopilot.yml/dispatches',headers={'Authorization':'Bearer '+tok[0],'Accept':'application/vnd.github+json'},json={'ref':'main'}); return True
    except Exception as e: log.warning('dispatch: %s',safe_error(e)); return False
NOW_MSG='Cloud render shuru ho gaya ✓ 10-40 min mein videos Step 3 mein dikhenge'
LATER_MSG='Line mein lag gaya: agla cloud run (1 ghante ke andar) banayega'

def _pin_key(platform,handle):
    try: handle,_=canonical_pin(platform,handle)
    except ValueError: handle=str(handle).strip()
    return platform+':'+handle
def import_to_tray(db,src_url,title,rights,media_url=None):
    """Download an authorized media file to the cloud tray and register it as a ready source."""
    with tempfile.TemporaryDirectory() as td:
        p=Path(td)/'m'; ct=fetch_media(media_url or src_url,p) if not media_url else (download_ig(media_url,p))
        ext='.mp4' if 'video' in (ct or 'video') else '.mp3'; name=tray.safe_name((title or 'media')[:50]+ext); tray.upload_file(str(p),name)
    sid=tray.source_id(name); db.req('POST','sources',data=[{'id':sid,'platform':'tray','title':(title or name)[:200],'url':src_url,'object_path':'b2:'+name,'rights':bool(rights),'published_at':iso(now())}],prefer='resolution=ignore-duplicates,return=minimal'); return sid
def download_ig(url,p):
    from .providers import download
    download(url,p); return 'video/mp4'
def discover_pins(db,settings,force=False):
    """Discover metadata; ready Instagram originals are fetched at render time."""
    pins=settings.get('pins') or []; changed=False; new=0
    for pin in pins:
        try:
            h,url=canonical_pin(pin['platform'],pin['url'])
            if (h,url)!=(pin['handle'],pin['url']): pin.update(handle=h,url=url); changed=True
            last=pin.get('checked')
            if not force and last and parse(last)>now()-dt.timedelta(hours=6): continue
            authorized=pin.get('auth')=='authorized'
            if pin['platform']=='youtube': rows=youtube_import(pin['url'])
            elif authorized: rows=instagram_import(pin['url'])
            else: rows=ig_discovery(pin['handle'])
            existing={r['id']:r for r in db.all('sources')}
            fresh=[]; upgraded=0
            for r in unique_sources(rows):
                old=existing.get(r['id']) or (existing.get('igm:'+r['id'][3:]) if r['id'].startswith('ig:') else None)
                allowed=authorized and r['platform']=='instagram' and bool(r.get('media_id'))
                if old:
                    # Upgrade metadata in place, preserving the original job/source identity.
                    if allowed and not ready_source(old):
                        db.req('PATCH','sources',{'id':'eq.'+old['id']},{'media_id':r['media_id'],'rights':True}); upgraded+=1
                    continue
                r['rights']=bool(allowed); fresh.append(r)
            if fresh: db.req('POST','sources',data=fresh,prefer='resolution=ignore-duplicates,return=minimal')
            new+=len(fresh)+upgraded
            pin.update(checked=iso(now()),status=f'ok · {len(fresh)} new · {upgraded} authorized · {len(rows)} seen',count=len(rows))
        except Exception as e: pin.update(checked=iso(now()),status='⚠ '+safe_error(e))
        changed=True
    if changed:
        cur=db.settings(); cur['pins']=pins; db.req('PATCH','settings',{'id':'eq.1'},{'data':cur})
    return new

def fill_calendar(db,settings,start=None):
    """Automatic calendar: every ready source gets the next free (random) slot on a connected channel."""
    if not settings.get('auto_calendar',True) and start is None: return 0
    # Reference videos (other channels / links) give only a topic: derive an original-content source for each.
    refs=[s for s in db.all('sources',{'rights':'eq.false','platform':'eq.youtube'})]
    if refs: db.req('POST','sources',data=[{'id':'orig:'+s['id'],'platform':'original','title':s['title'][:200],'url':s.get('url') or '','object_path':'gen:'+s['id'],'rights':True,'published_at':s.get('published_at')} for s in refs],prefer='resolution=ignore-duplicates,return=minimal')
    jobs=db.all('jobs'); room=calendar_capacity(jobs)
    rows=calendar([s for s in db.all('sources',{'rights':'eq.true'}) if ready_source(s)],jobs,start or now().astimezone(ZoneInfo(settings['timezone'])).date().isoformat(),settings)[:room] if room else []
    if rows: db.req('POST','jobs',data=rows,prefer='resolution=ignore-duplicates,return=minimal')
    return len(rows)

def channel_dp(settings,folder):
    """Channel avatar for the watermark/end card (official API); None keeps a neutral badge."""
    try:
        from .providers import yt_query
        th=yt_query('channels',part='snippet',id=settings['channel'])['items'][0]['snippet']['thumbnails']; url=(th.get('high') or th.get('medium') or th['default'])['url']
        f=Path(folder)/'dp.jpg'; f.write_bytes(api('GET',url).content); return f
    except Exception as e: log.warning('dp: %s',safe_error(e)); return None
def needs_render():
    # Cheap check used by GitHub Actions before installing FFmpeg.
    db=DB(); settings=db.settings(); housekeeping(db,settings)
    try: discover_pins(db,settings)
    except Exception as e: log.warning('pins: %s',safe_error(e))
    settings=db.settings()
    try: fill_calendar(db,settings)
    except Exception as e: log.warning('calendar: %s',safe_error(e))
    if not settings.get('enabled'): return False
    if settings.get('force_day'): return True
    horizon=iso(now()+dt.timedelta(minutes=int(settings.get('lead_minutes',45))))
    return bool(db.all('jobs',{'status':'in.(queued,retry)','publish_at':'lte.'+horizon,'retry_at':'lte.'+iso(now()),'select':'id','limit':'1'}))

def housekeeping(db,settings):
    # Expired running locks are held for review if upload might have started.
    for j in db.all('jobs',{'status':'eq.running','updated_at':'lt.'+iso(now()-dt.timedelta(minutes=100))}):
        db.update(j['id'],status='held' if j.get('upload_session') else ('retry' if j['attempts']<3 else 'failed'),error='Interrupted worker; review uncertain uploads',retry_at=iso(now()))
    for j in db.all('jobs',{'status':'eq.processing'}):
        try: check_youtube(db,j,settings)
        except Exception as e: db.update(j['id'],error=safe_error(e))
    # Scheduled private videos publish independently on YouTube; reflect status after deadline.
    for j in db.all('jobs',{'status':'eq.scheduled','publish_at':'lte.'+iso(now())}):
        try:
            rows=api('GET',YT+'videos',params={'part':'status','id':j['youtube_id']},headers={'Authorization':'Bearer '+access(db,ykey(db,j.get('target_channel')))}).json()['items'];
            if rows and rows[0]['status']['privacyStatus']=='public': db.update(j['id'],status='published',stage='done',error=None)
            elif parse(j['publish_at'])<now()-dt.timedelta(hours=2): db.update(j['id'],status='held',error='Not public after scheduled time; check YouTube Studio')
        except Exception as e: db.update(j['id'],error=safe_error(e))
    # Mark missed deadlines rather than silently losing queued jobs.
    for j in db.all('jobs',{'status':'in.(queued,retry)','publish_at':'lte.'+iso(now()+dt.timedelta(minutes=5))}):
        if j['attempts']<3: db.update(j['id'],status='retry',publish_at=iso(now()+dt.timedelta(minutes=150)),retry_at=iso(now()),error=None)  # keep going: next slot
        else: db.update(j['id'],status='failed',error='3 baar fail: logs dekho')
    for j in db.all('jobs',{'status':'eq.review','publish_at':'lte.'+iso(now()+dt.timedelta(minutes=5))}):
        db.update(j['id'],status='held',error='Not approved before publish time; video kept private')
    # Free Media Tray space once a video is safely on YouTube.
    if settings.get('tray_cleanup',True) and tray.enabled():
        done={j['source_id'] for j in db.all('jobs',{'status':'in.(scheduled,published)','select':'source_id'})}
        for s in db.all('sources',{'object_path':'like.b2:*'}):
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
            source_file(s,src); original=settings.get('audio_mode','original')=='original'
            (extract_original if original else extract)(src,audio)
            keep_media=settings.get('keep_generated_media',False)
            if keep_media:
                if not tray.enabled(): raise ValueError('Enable B2 Media Tray or turn off generated-media archiving')
                archive(id,j['attempts'],'audio',audio)
            db.update(id,stage='director'); transcript=transcribe(audio); plan=director(transcript); ch=j.get('target_channel') or settings['channel']; cinfo=next((c for c in channels_of(settings) if c['id']==ch),{}); hdl=cinfo.get('handle') or settings.get('handle','unseensachh')
            try: db.update(id,history=[{'plan3d':studio3d.build(transcript,plan,min(174.5,audio_duration(audio)),hdl),'hook':plan.get('hook','')}])
            except Exception as e: log.warning('plan preview: %s',safe_error(e))
            db.update(id,stage='render',title=plan['title'],description=plan['description']); info=render(audio,transcript,plan,video,hdl,channel_dp({'channel':ch},p)); db.update(id,history=[{**info,'hook':plan.get('hook','')}])
            # Step 4 Polish (free, replaces Canva): loudness to YouTube level + clean final export.
            db.update(id,stage='canva'); pol=p/'final.mp4'
            import subprocess
            r=subprocess.run(['ffmpeg','-y','-v','error','-i',str(video),'-c:v','copy','-af','loudnorm=I=-14:TP=-1.5:LRA=11','-c:a','aac','-b:a','192k','-ar','48000','-map_metadata','-1','-movflags','+faststart',str(pol)],capture_output=True,text=True)
            if r.returncode==0 and pol.stat().st_size>0: video=final=pol
            else: log.warning('polish: %s',r.stderr[-200:])
            if False:
                # Canva is a required step when ON: render -> Canva -> export -> YouTube. No silent skip.
                if not db.creds('canva'): raise ValueError('Canva connected nahi hai: Step 4 mein Canva connect karo')
                db.update(id,stage='canva'); final=p/'canva.mp4'; design=canva_export(db,video,final); check(final,video); db.update(id,history=[{**info,'hook':plan.get('hook',''),'canva_design':design}])
            if original and audio_duration(final)+0.25<audio_duration(audio):
                raise ValueError('Rendered video cut original audio; fix renderer before upload')
            if keep_media: archive(id,j['attempts'],'final',final)
            fresh=db.settings()
            if not fresh.get('enabled') or ch not in {c['id'] for c in channels_of(fresh) if c.get('on',True)}: raise ValueError('Paused or channel switched off before upload')
            youtube_upload(db,j,fresh,final,plan['title'],plan['description'])
        return {'status':'processing','job':id}
    except Exception as e:
        log.exception('job %s failed',id)
        current=db.req('GET','jobs',{'id':'eq.'+str(id)})[0]
        if current['status']=='processing': return {'status':'processing','job':id}
        db.update(id,status='held' if current.get('upload_session') else ('retry' if j['attempts']<3 else 'failed'),error=safe_error(e),retry_at=iso(now()+dt.timedelta(minutes=10))); return {'status':'failed','job':id}

def dispatch(body,spawn):
    db=DB(); op=body.get('op'); settings=db.settings()
    if op=='state':
        return {'settings':settings,'sources':db.all('sources',{'order':'published_at.asc.nullslast'}),'jobs':db.all('jobs',{'select':'id,source_id,publish_at,status,stage,attempts,youtube_id,title,description,error,history','order':'publish_at.asc'}),'connections':{p:bool(db.creds(p)) for p in ('youtube','canva')},'channels':[c for c in channels_of(settings) if c.get('id')],'canva_ready':bool(os.getenv('CANVA_CLIENT_ID') and os.getenv('CANVA_TEMPLATE_ID')),'instant':(os.getenv('GITHUB_DISPATCH_TOKEN') or 'unset')!='unset','meta':bool(os.getenv('META_ACCESS_TOKEN'))}
    if op=='settings':
        incoming=body['settings']; allowed={'daily','times','timezone','lead_minutes','canva','monthly_jobs','made_for_kids','synthetic','order','enabled','review','tray_cleanup','auto_calendar','audio_mode','keep_generated_media','random_times','window'}; settings.update({k:v for k,v in incoming.items() if k in allowed}); validate_settings(settings)
        if settings.get('audio_mode','original') not in ('original','enhanced'): raise ValueError('Invalid audio mode')
        if type(settings.get('keep_generated_media',False)) is not bool: raise ValueError('Invalid archive setting')
        if settings.get('enabled') and not db.creds('youtube'): raise ValueError('Connect YouTube first')
        if settings.get('canva') and not db.creds('canva'): raise ValueError('Connect Canva first')
        db.req('PATCH','settings',{'id':'eq.1'},{'data':settings}); fill_calendar(db,settings); return {'ok':True}
    if op=='channel':
        chans=[c for c in channels_of(settings) if c.get('id')]; c=next((x for x in chans if x['id']==body['id']),None)
        if not c: raise ValueError('Channel not connected')
        if body.get('remove'):
            if c['id']==settings.get('channel') and len(chans)>1: raise ValueError('Main channel hatane se pehle doosre channels hatao')
            chans.remove(c); db.req('DELETE','credentials',{'id':'eq.youtube:'+c['id']})
            for j in db.all('jobs',{'target_channel':'eq.'+c['id'],'status':'in.(queued,retry)'}): db.req('DELETE','jobs',{'id':'eq.'+str(j['id'])})
        else:
            if 'daily' in body: c['daily']=int(body['daily'])
            if 'on' in body: c['on']=bool(body['on'])
        settings['channels']=chans; validate_settings(settings)
        if 'daily' in body or body.get('remove'):
            # Re-plan future queued slots for this channel with the new count.
            for j in db.all('jobs',{'target_channel':'eq.'+c['id'],'status':'eq.queued','attempts':'eq.0'}): db.req('DELETE','jobs',{'id':'eq.'+str(j['id'])})
        db.req('PATCH','settings',{'id':'eq.1'},{'data':settings}); n=fill_calendar(db,settings)
        return {'ok':True,'message':f'Channel update ho gaya ✓ calendar: {n} slot'}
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
        n=fill_calendar(db,settings,body['start']); return {'count':n,'message':f'Calendar update ✓ {n} naye slot'}
    if op=='reschedule':
        job=db.req('GET','jobs',{'id':'eq.'+str(int(body['id']))})[0]; when=parse(body['publish_at']); tz=ZoneInfo(settings['timezone']);
        if when<=now()+dt.timedelta(minutes=5): raise ValueError('Choose a future time')
        if job['status'] not in ('queued','retry','failed','scheduled','held'): raise ValueError('Cannot reschedule a running or published job')
        ch=job.get('target_channel') or settings.get('channel'); lim=next((int(c.get('daily',1)) for c in channels_of(settings) if c['id']==ch),settings['daily'])
        peers=[j for j in db.all('jobs') if j['id']!=job['id'] and (j.get('target_channel') or settings.get('channel'))==ch and parse(j['publish_at']).astimezone(tz).date()==when.astimezone(tz).date()]
        if len(peers)>=lim or any(parse(j['publish_at'])==when for j in peers): raise ValueError('Daily limit or time collision')
        if job.get('upload_session'): raise ValueError('Resolve uncertain upload in YouTube Studio first')
        if job['attempts']>=3 and not job.get('youtube_id'): raise ValueError('Retry limit reached; review worker logs before manual reset')
        if job.get('youtube_id'):
            if not settings.get('enabled'): raise ValueError('Enable scheduling first')
            api('PUT',YT+'videos',params={'part':'status'},headers={'Authorization':'Bearer '+access(db,ykey(db,ch))},json={'id':job['youtube_id'],'status':{'privacyStatus':'private','publishAt':iso(when),'selfDeclaredMadeForKids':settings['made_for_kids'],'containsSyntheticMedia':settings['synthetic']}}); db.update(job['id'],publish_at=iso(when),status='scheduled',error=None)
        else: db.update(job['id'],publish_at=iso(when),status='queued',retry_at=iso(now()),error=None)
        return {'ok':True}
    if op=='approve':
        j=db.req('GET','jobs',{'id':'eq.'+str(int(body['id']))})[0]
        if j['status']!='review': raise ValueError('Only videos waiting for approval')
        db.update(j['id'],status='processing',history=(j.get('history') or [])+[{'approved':iso(now())}],error=None); return {'ok':True,'message':'Approved; it will be scheduled on the next run.'}
    if op=='tray':
        tray.sync_creds(db)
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
            if is_generated(name): raise ValueError('Generated media cannot be registered as an original')
            rows.append({'id':tray.source_id(name),'platform':'tray','title':str(x.get('title') or name.rsplit('/',1)[-1])[:200],'url':'','object_path':'b2:'+name,'rights':True,'published_at':iso(base+dt.timedelta(seconds=i))})
        if rows: db.req('POST','sources',data=rows,prefer='resolution=ignore-duplicates,return=minimal')
        want={x['id'] for x in channels_of(settings) if x.get('id')}; pick=[str(x.get('channel') or '') for x in body.get('items') or []]
        if any(c in want for c in pick):
            settings.setdefault('assign',{}).update({r['id']:c for r,c in zip(rows,pick) if c in want}); db.req('PATCH','settings',{'id':'eq.1'},{'data':settings})
        n=fill_calendar(db,settings,now().astimezone(ZoneInfo(settings['timezone'])).date().isoformat())
        return {'count':len(rows),'message':f'{len(rows)} file add ✓ calendar mein {n} video lag gaye'}
    if op=='tray_bind':
        if body.get('rights') is not True: raise ValueError('Confirm media reuse permission')
        name=str(body.get('name','')); target=db.source(str(body['id']))
        if is_generated(name): raise ValueError('Choose an original media file, not a generated output')
        if target['platform'] not in ('youtube','instagram'): raise ValueError('Select a discovered video')
        if name not in {f['name'] for f in tray.files()}: raise ValueError('File not found in tray')
        path='b2:'+name
        if db.all('jobs',{'source_id':'eq.'+target['id'],'status':'in.(running,review,processing,scheduled,published)'}): raise ValueError('Source already in production or uploaded')
        attached=db.all('sources',{'object_path':'eq.'+path})
        for other in attached:
            if other['id']==target['id']: continue
            if other['platform']!='tray' or db.all('jobs',{'source_id':'eq.'+other['id']}): raise ValueError('File is already assigned or scheduled')
            db.req('PATCH','sources',{'id':'eq.'+other['id']},{'object_path':None,'rights':False})
        db.req('PATCH','sources',{'id':'eq.'+target['id']},{'object_path':path,'rights':True})
        return {'ok':True,'message':'Original media linked to discovered video; build calendar to schedule'}
    if op=='tray_delete':
        name=str(body.get('name',''))
        for source in db.all('sources',{'object_path':'eq.b2:'+name}):
            if db.all('jobs',{'source_id':'eq.'+source['id'],'status':'in.(queued,retry,running,review,processing)','select':'id'}): raise ValueError('File is scheduled; reschedule or wait until it is uploaded')
        tray.delete(name); db.req('PATCH','sources',{'object_path':'eq.b2:'+name},{'object_path':None,'rights':False}); return {'ok':True,'message':'Deleted from tray'}
    if op=='pin':
        plat=body.get('platform'); raw=str(body.get('handle','')).strip(); auth=body.get('auth','metadata')
        if plat not in ('instagram','youtube') or auth not in ('authorized','metadata') or not raw: raise ValueError('Platform, profile and authorization required')
        h,url=canonical_pin(plat,raw)
        pins=[p for p in settings.get('pins') or [] if _pin_key(p['platform'],p['handle'])!=_pin_key(plat,h)]
        if len(pins)>=50: raise ValueError('Max 50 pins')
        pins.append({'platform':plat,'handle':h,'url':url,'auth':auth,'added':iso(now()),'status':'pending first check'}); settings['pins']=pins
        db.req('PATCH','settings',{'id':'eq.1'},{'data':settings}); n=discover_pins(db,db.settings(),force=True); return {'ok':True,'message':f'Pinned. {n} new item(s) found.'}
    if op=='unpin':
        settings['pins']=[p for p in settings.get('pins') or [] if _pin_key(p['platform'],p['handle'])!=_pin_key(body.get('platform',''),str(body.get('handle','')))]
        db.req('PATCH','settings',{'id':'eq.1'},{'data':settings}); return {'ok':True,'message':'Unpinned (imported items kept)'}
    if op=='reset':
        # Owner-confirmed wipe of app data (YouTube videos are not touched).
        if body.get('confirm')!='DELETE ALL': raise ValueError('Confirm text required')
        for j in db.all('jobs'): db.req('DELETE','jobs',{'id':'eq.'+str(j['id'])})
        for s in db.all('sources'): db.req('DELETE','sources',{'id':'eq.'+s['id']})
        n=0
        try:
            tray.sync_creds(db)
            for f in tray.files(): tray.delete(f['name']); n+=1
        except Exception as e: log.warning('reset tray: %s',safe_error(e))
        for k in ('pins','assign','force_day'): settings.pop(k,None)
        db.req('PATCH','settings',{'id':'eq.1'},{'data':settings}); return {'ok':True,'tray':n}
    if op=='pins_check':
        n=discover_pins(db,settings,force=True); c=fill_calendar(db,db.settings()); return {'count':n,'message':f'{n} naye video mile ✓ calendar mein {c} lag gaye'}
    if op=='reference':
        from .providers import yt_query
        m=re.search(r'(?:v=|youtu\.be/|shorts/)([A-Za-z0-9_-]{11})',str(body.get('url','')))
        if not m: raise ValueError('YouTube video link sahi nahi hai')
        it=yt_query('videos',part='snippet',id=m.group(1))['items']
        if not it: raise ValueError('Video nahi mila')
        sn=it[0]['snippet']; db.req('POST','sources',data=[{'id':'yt:'+m.group(1),'platform':'youtube','title':sn['title'][:200],'url':'https://youtu.be/'+m.group(1),'published_at':sn['publishedAt'],'rights':False}],prefer='resolution=ignore-duplicates,return=minimal')
        c=fill_calendar(db,settings,now().astimezone(ZoneInfo(settings['timezone'])).date().isoformat()); return {'ok':True,'message':f'Topic add ✓ calendar mein {c} video lag gaya (original script banegi)'}
    if op=='tray_import_url':
        if body.get('rights') is not True: raise ValueError('Confirm you own or have permission for this media')
        urls=[u.strip() for u in str(body.get('urls','')).split() if u.strip()][:10]; done=0; errs=[]
        for u in urls:
            try: import_to_tray(db,u,u.rsplit('/',1)[-1].split('?')[0],True); done+=1
            except Exception as e: errs.append(safe_error(e))
        return {'count':done,'message':f'{done} imported'+(' · '+errs[0] if errs else '')}
    if op=='tray_link': return {'url':tray.link(str(body.get('name','')))}
    if op=='final_link':
        pre=f"tray/generated/{int(body['id'])}/"; fs=sorted((f for f in tray.files() if f['name'].startswith(pre) and '-final-' in f['name']),key=lambda f:f['uploaded'])
        if not fs: raise ValueError('Final video tray mein nahi hai: Step 5 mein "Final video tray mein rakho" ON karo')
        return {'url':tray.link(fs[-1]['name']),'name':fs[-1]['name']}
    if op=='regenerate':
        j=db.req('GET','jobs',{'id':'eq.'+str(int(body['id']))})[0]
        if j.get('youtube_id') or j.get('upload_session'): raise ValueError('Ye video YouTube par ja chuka hai: pehle YouTube Studio se delete karo')
        if j['status']=='running': raise ValueError('Abhi ban raha hai, thoda ruko')
        db.update(j['id'],status='queued',stage='calendar',attempts=0,retry_at=iso(now()),error=None,history=[])
        settings['force_day']=parse(j['publish_at']).astimezone(ZoneInfo(settings['timezone'])).date().isoformat(); db.req('PATCH','settings',{'id':'eq.1'},{'data':settings})
        return {'ok':True,'message':NOW_MSG if gh_dispatch() else LATER_MSG}
    if op=='connect': return {'url':oauth_start(db,body['provider'])}
    if op=='run_day':
        day=dt.date.fromisoformat(body['day']).isoformat(); settings['force_day']=day
        for j in db.all('jobs',{'status':'eq.retry','attempts':'lt.3'}): db.update(j['id'],retry_at=iso(now()))
        db.req('PATCH','settings',{'id':'eq.1'},{'data':settings}); return {'ok':True,'message':NOW_MSG if gh_dispatch() else LATER_MSG}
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
    S3D=Path(os.getenv('STUDIO3D_DIR','/root/studio3d')).resolve()
    @app.get('/studio3d/{path:path}')
    def studio(path:str):
        f=(S3D/path).resolve()
        if S3D not in f.parents or 'plans' in f.parts or not f.is_file(): raise HTTPException(404)
        return FileResponse(f,headers={'X-Content-Type-Options':'nosniff','Cache-Control':'public, max-age=3600'})
    @app.get('/oauth/{provider}')
    def callback(provider:str,state:str='',code:str='',error:str=''):
        if provider not in ('youtube','canva') or error or not state or not code: return PlainTextResponse('Authorization cancelled or invalid.',status_code=400)
        try: oauth_finish(DB(),provider,state,code); return PlainTextResponse('Connected. Close this tab and refresh your dashboard.')
        except Exception as e: return PlainTextResponse(safe_error(e),status_code=400)
    return app
