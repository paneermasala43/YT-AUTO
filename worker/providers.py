import os, re, time, json, secrets, base64, hashlib, datetime as dt
from urllib.parse import urlparse, urlencode, quote
from pathlib import Path
import requests
from .core import api, env, now, iso, parse, DB
YT='https://www.googleapis.com/youtube/v3/'
CANVA='https://api.canva.com/rest/v1/'

def yt_query(endpoint,**params):
    # Official Data API: API key if set, else the owner's connected YouTube OAuth token (public metadata reads only).
    k=(os.getenv('YOUTUBE_API_KEY') or '').split()
    if k: return api('GET',YT+endpoint,params={**params,'key':k[0]}).json()
    return api('GET',YT+endpoint,params=params,headers={'Authorization':'Bearer '+access(DB(),'youtube')}).json()
def youtube_import(url):
    u=urlparse(url); parts=u.path.strip('/').split('/'); host=u.hostname
    if host not in ('youtube.com','www.youtube.com','m.youtube.com','youtu.be'): raise ValueError('Use YouTube channel or video URL')
    if host=='youtu.be' or parts[0] in ('shorts','watch'):
        from urllib.parse import parse_qs
        id=parts[0] if host=='youtu.be' else (parts[1] if parts[0]=='shorts' and len(parts)>1 else parse_qs(u.query).get('v',[''])[0]); ids=[id]
    else:
        if parts[0].startswith('@'): p={'forHandle':parts[0]}
        elif len(parts)>1 and parts[0]=='channel': p={'id':parts[1]}
        else: raise ValueError('Use @handle or /channel/UC... URL')
        ch=yt_query('channels',part='contentDetails',**p)['items'];
        if not ch: raise ValueError('Channel not found')
        playlist=ch[0]['contentDetails']['relatedPlaylists']['uploads']; ids=[]; token=None
        for _ in range(100):
            result=yt_query('playlistItems',part='contentDetails',playlistId=playlist,maxResults=50,**({'pageToken':token} if token else {})); ids.extend(i['contentDetails']['videoId'] for i in result['items']); token=result.get('nextPageToken')
            if not token: break
        if token: raise ValueError('Channel exceeds 5000 items; import individual links instead')
    out=[]
    for i in range(0,len(ids),50):
        for v in yt_query('videos',part='snippet,contentDetails',id=','.join(ids[i:i+50])).get('items',[]):
            m=re.fullmatch(r'PT(?:(\d+)H)?(?:(\d+)M)?(?:(\d+)S)?',v['contentDetails']['duration']); duration=sum(int(n or 0)*mul for n,mul in zip(m.groups(),[3600,60,1])) if m else 99999
            if 0<duration<=180:
                out.append(dict(id='yt:'+v['id'],platform='youtube',title=v['snippet']['title'],url='https://www.youtube.com/watch?v='+v['id'],published_at=v['snippet']['publishedAt']))
    return out

def graph(path,**params):
    root='https://graph.facebook.com/'+os.getenv('META_GRAPH_VERSION','v26.0')+'/'
    return api('GET',root+path,params={**params,'access_token':env('META_ACCESS_TOKEN')}).json()
def instagram_import(url):
    u=urlparse(url); p=u.path.strip('/').split('/');
    if u.hostname not in ('instagram.com','www.instagram.com'): raise ValueError('Use Instagram profile/reel URL')
    account=env('META_IG_USER_ID'); me=graph(account,fields='username')['username']; individual=p[0] in ('reel','reels','p') and len(p)>1
    if not individual and p[0].lower()!=me.lower(): raise ValueError('Only authorized Professional Instagram profile is supported')
    out=[]; after=None
    for _ in range(100):
        r=graph(account+'/media',fields='id,caption,media_type,media_product_type,permalink,timestamp',limit=50,**({'after':after} if after else {}))
        for v in r.get('data',[]):
            if v.get('media_type')=='VIDEO' and v.get('media_product_type')=='REELS' and (not individual or p[1] in v.get('permalink','').split('/')):
                out.append(dict(id='ig:'+v['id'],platform='instagram',title=(v.get('caption') or 'Reel')[:200],url=v['permalink'],published_at=v['timestamp'],media_id=v['id']))
        if not r.get('paging',{}).get('next'): break
        after=r['paging']['cursors']['after']
    else: raise ValueError('Instagram import exceeded 5000 items')
    if individual and not out: raise ValueError('Reel not found in authorized account')
    return out

def ig_discovery(username):
    """Metadata of another Instagram professional account via official Business Discovery (needs Meta token)."""
    me=env('META_IG_USER_ID'); u=str(username).lower()
    if not re.fullmatch(r'[a-z0-9._]{1,30}',u): raise ValueError('Invalid Instagram username')
    out=[]; after=None; seen=set()
    for _ in range(100):
        cursor=f'.after({after})' if after else ''
        r=graph(me,fields=f'business_discovery.username({u}){{media.limit(50){cursor}{{id,caption,permalink,timestamp,media_type,media_product_type,thumbnail_url}}}}')
        media=r.get('business_discovery',{}).get('media',{})
        for v in media.get('data',[]):
            if v.get('media_type')=='VIDEO' and v.get('media_product_type') in (None,'REELS') and v['id'] not in seen:
                seen.add(v['id']); out.append(dict(id='ig:'+v['id'],platform='instagram',title=(v.get('caption') or 'Reel')[:200],url=v['permalink'],published_at=v['timestamp']))
        if not media.get('paging',{}).get('next'): return out
        token=media.get('paging',{}).get('cursors',{}).get('after')
        if not token or token==after or not re.fullmatch(r'[A-Za-z0-9_+=/.-]+',token): raise ValueError('Invalid Instagram pagination cursor')
        after=token
    raise ValueError('Instagram discovery exceeded 5000 items')

def fetch_media(url,path):
    """Direct authorized media file URL (https, audio/video only). Not for platform page URLs."""
    host=(urlparse(url).hostname or '').lower()
    if urlparse(url).scheme!='https': raise ValueError('Use an https direct media URL')
    if any(host.endswith(d) for d in ('youtube.com','youtu.be','instagram.com','facebook.com','tiktok.com')): raise ValueError('Platform page links are not media files; pin the source instead')
    with requests.get(url,stream=True,timeout=(15,90),allow_redirects=True) as r:
        ct=r.headers.get('Content-Type','')
        if r.status_code!=200 or not (ct.startswith('audio/') or ct.startswith('video/') or ct=='application/octet-stream'): raise ValueError('URL is not a downloadable audio/video file')
        total=0
        with open(path,'wb') as f:
            for c in r.iter_content(65536):
                total+=len(c)
                if total>180_000_000: raise ValueError('Media exceeds 180 MB')
                f.write(c)
    return ct

def download(url,path,headers=None,max_bytes=180_000_000):
    with requests.get(url,headers=headers,stream=True,timeout=(15,90),allow_redirects=False) as r:
        if r.status_code!=200: raise RuntimeError('Media download failed: HTTP '+str(r.status_code))
        total=0
        with open(path,'wb') as f:
            for chunk in r.iter_content(65536):
                total+=len(chunk)
                if total>max_bytes: raise ValueError('Media exceeds 180 MB input limit')
                f.write(chunk)
        if not total: raise ValueError('Empty media')

def source_file(s,path):
    if not s['rights']: raise ValueError('Rights not confirmed')
    if (s.get('object_path') or '').startswith('gen:'):
        from .original import make_audio
        make_audio(s['title'],path); return
    if (s.get('object_path') or '').startswith('b2:'):
        from . import tray
        tray.download_to(s['object_path'][3:],path,download); return
    if s.get('object_path'):
        p=s['object_path'];
        if p.startswith('/') or '..' in p.split('/'): raise ValueError('Invalid object path')
        key=env('SUPABASE_SERVICE_ROLE_KEY'); download(env('SUPABASE_URL').rstrip('/')+'/storage/v1/object/authenticated/originals/'+quote(p,safe='/'),path,{'apikey':key,**({'Authorization':'Bearer '+key} if key.startswith('eyJ') else {})}); return
    if s['platform']=='instagram' and s.get('media_id'):
        url=graph(s['media_id'],fields='media_url')['media_url']; host=urlparse(url).hostname or ''
        if urlparse(url).scheme!='https' or not any(host.endswith('.'+d) for d in ('cdninstagram.com','fbcdn.net')): raise ValueError('Unrecognized Instagram CDN')
        download(url,path); return
    raise ValueError('Upload authorized original to private originals bucket; link metadata alone is not a media source')

def redirect(provider): return env('OAUTH_BASE_URL').rstrip('/')+'/oauth/'+provider

def ykey(db,cid):
    """Credential row for one connected channel (legacy main channel uses 'youtube')."""
    return 'youtube:'+cid if cid and db.creds('youtube:'+cid) else 'youtube'

def oauth_start(db,provider):
    if provider not in ('youtube','canva'): raise ValueError('Unknown provider')
    state=secrets.token_urlsafe(32); verifier=secrets.token_urlsafe(64); challenge=base64.urlsafe_b64encode(hashlib.sha256(verifier.encode()).digest()).decode().rstrip('=')
    db.save_creds('oauth:'+state,{'provider':provider,'verifier':verifier,'expires':iso(now()+dt.timedelta(minutes=10))})
    params={'state':state,'response_type':'code','redirect_uri':redirect(provider),'code_challenge':challenge,'code_challenge_method':'S256'}
    if provider=='youtube':
        params.update(client_id=env('GOOGLE_CLIENT_ID'),scope='https://www.googleapis.com/auth/youtube',access_type='offline',prompt='consent'); root='https://accounts.google.com/o/oauth2/v2/auth'
    else:
        params.update(client_id=env('CANVA_CLIENT_ID'),scope='asset:write asset:read design:content:write design:content:read brandtemplate:content:read brandtemplate:meta:read',code_challenge_method='s256'); root='https://www.canva.com/api/oauth/authorize'
    return root+'?'+urlencode(params)

def token_request(provider,data):
    if provider=='youtube': return api('POST','https://oauth2.googleapis.com/token',data={**data,'client_id':env('GOOGLE_CLIENT_ID'),'client_secret':env('GOOGLE_CLIENT_SECRET')}).json()
    return api('POST',CANVA+'oauth/token',auth=(env('CANVA_CLIENT_ID'),env('CANVA_CLIENT_SECRET')),data=data).json()

def oauth_finish(db,provider,state,code):
    record=db.creds('oauth:'+state)
    if not record or record['provider']!=provider or parse(record['expires'])<now(): raise ValueError('Expired/invalid OAuth state')
    db.req('DELETE','credentials',{'id':'eq.oauth:'+state})
    token=token_request(provider,{'grant_type':'authorization_code','code':code,'code_verifier':record['verifier'],'redirect_uri':redirect(provider)})
    if not token.get('refresh_token'): raise ValueError('Provider did not return refresh token; reconnect with consent')
    token['expires_at']=iso(now()+dt.timedelta(seconds=int(token['expires_in'])))
    if provider!='youtube': db.save_creds(provider,token); return
    from .core import channels_of
    info=api('GET',YT+'channels',params={'part':'snippet','mine':'true'},headers={'Authorization':'Bearer '+token['access_token']}).json()['items']
    if len(info)!=1: raise ValueError('Select one YouTube channel')
    cid=info[0]['id']; sn=info[0]['snippet']; db.save_creds('youtube:'+cid,token); settings=db.settings()
    if not settings.get('channel') or settings['channel']==cid:
        db.save_creds('youtube',token); settings.update(channel=cid,channel_name=sn['title'])
    chans=[c for c in channels_of(settings) if c.get('id')]
    if cid not in [c['id'] for c in chans]: chans.append({'id':cid,'name':sn['title'],'handle':(sn.get('customUrl') or '').lstrip('@'),'daily':1,'on':True})
    settings['channels']=chans; db.req('PATCH','settings',{'id':'eq.1'},{'data':settings})

def access(db,provider):
    t=db.creds(provider)
    if not t: raise ValueError('Connect '+provider+' first')
    if parse(t['expires_at'])>now()+dt.timedelta(minutes=3): return t['access_token']
    n=token_request(provider,{'grant_type':'refresh_token','refresh_token':t['refresh_token']}); t.update(n); t['expires_at']=iso(now()+dt.timedelta(seconds=int(n['expires_in']))); db.save_creds(provider,t); return t['access_token']

def canva_export(db,src,dst):
    h={'Authorization':'Bearer '+access(db,'canva')}; template=env('CANVA_TEMPLATE_ID'); field=os.getenv('CANVA_VIDEO_FIELD','video')
    def poll(path):
        for _ in range(45):
            job=api('GET',CANVA+path,headers=h).json()['job']; status=job['status']
            if status=='success': return job
            if status in ('failed','failure'): raise RuntimeError('Canva job failed')
            time.sleep(3)
        raise RuntimeError('Canva job timeout')
    with open(src,'rb') as f:
        upload=api('POST',CANVA+'asset-uploads',headers={**h,'Content-Type':'application/octet-stream','Asset-Upload-Metadata':json.dumps({'name_base64':base64.b64encode(b'Short.mp4').decode()})},data=f,timeout=180).json()['job']
    asset=poll('asset-uploads/'+upload['id'])['asset']['id']
    try:
        job=api('POST',CANVA+'autofills',headers=h,json={'brand_template_id':template,'data':{field:{'type':'video','asset_id':asset}}}).json()['job']
        design=poll('autofills/'+job['id'])['result']['design']['id']
        exp=api('POST',CANVA+'exports',headers=h,json={'design_id':design,'format':{'type':'mp4','quality':'vertical_1080p'}}).json()['job']; out=poll('exports/'+exp['id'])['urls']
        if len(out)!=1 or not (urlparse(out[0]).hostname or '').endswith('.canva.com'): raise ValueError('Unexpected Canva export')
        download(out[0],dst); return design
    finally:
        # Canva design may remain; deleting asset can affect the design, so retain for manual cleanup.
        pass

def youtube_upload(db,job,settings,path,title,desc):
    ch=job.get('target_channel') or settings['channel']
    token=access(db,ykey(db,ch)); h={'Authorization':'Bearer '+token}; channel=api('GET',YT+'channels',params={'part':'id','mine':'true'},headers=h).json()['items']
    if len(channel)!=1 or channel[0]['id']!=ch: raise ValueError('Connected YouTube channel mismatch')
    size=Path(path).stat().st_size
    # Start PRIVATE, schedule only after processing succeeds. Persist session before media bytes.
    metadata={'snippet':{'title':title,'description':desc,'categoryId':'22'},'status':{'privacyStatus':'private','selfDeclaredMadeForKids':settings['made_for_kids'],'containsSyntheticMedia':settings['synthetic']}}
    r=api('POST','https://www.googleapis.com/upload/youtube/v3/videos',params={'uploadType':'resumable','part':'snippet,status'},headers={**h,'X-Upload-Content-Length':str(size),'X-Upload-Content-Type':'video/mp4'},json=metadata)
    loc=r.headers['Location']; host=urlparse(loc).hostname
    if urlparse(loc).scheme!='https' or host not in ('www.googleapis.com','youtube.googleapis.com'): raise ValueError('Invalid upload URL')
    db.update(job['id'],stage='upload',target_channel=ch,upload_session=loc,upload_size=size,title=title,description=desc)
    with open(path,'rb') as f:
        response=api('PUT',loc,headers={**h,'Content-Type':'video/mp4','Content-Length':str(size),'Content-Range':f'bytes 0-{size-1}/{size}'},data=f,timeout=240)
    video=response.json()['id']; db.update(job['id'],youtube_id=video,status='processing',stage='youtube_processing',upload_session=None); return video

def check_youtube(db,job,settings):
    from .core import channels_of
    ch=job.get('target_channel') or settings.get('channel')
    if ch not in {c['id'] for c in channels_of(settings)}|{settings.get('channel')}:
        db.update(job['id'],status='held',error='Channel removed; review in YouTube Studio'); return
    h={'Authorization':'Bearer '+access(db,ykey(db,ch))}; vid=job['youtube_id']; items=api('GET',YT+'videos',params={'part':'status,processingDetails','id':vid},headers=h).json()['items']
    if not items: raise ValueError('Uploaded video not found')
    v=items[0]; status=v['status']; processing=v.get('processingDetails',{}).get('processingStatus')
    if status.get('uploadStatus') in ('failed','rejected','deleted') or processing in ('failed','terminated'): db.update(job['id'],status='held',stage='youtube',error='YouTube processing/review failed'); return
    if processing!='succeeded' and status.get('uploadStatus')!='processed': return
    if not settings['enabled']: db.update(job['id'],status='held',stage='youtube',error='Private video retained: automation paused'); return
    if parse(job['publish_at'])<=now()+dt.timedelta(minutes=3):
        # Slot already passed while rendering: publish right away instead of stopping.
        api('PUT',YT+'videos',params={'part':'status'},headers=h,json={'id':vid,'status':{'privacyStatus':'public','selfDeclaredMadeForKids':settings['made_for_kids'],'containsSyntheticMedia':settings['synthetic']}})
        db.update(job['id'],status='published',stage='done',error=None); return
    if settings.get('review') and not any(isinstance(h,dict) and h.get('approved') for h in job.get('history') or []):
        db.update(job['id'],status='review',stage='approval',error=None); return
    api('PUT',YT+'videos',params={'part':'status'},headers=h,json={'id':vid,'status':{'privacyStatus':'private','publishAt':iso(parse(job['publish_at'])),'selfDeclaredMadeForKids':settings['made_for_kids'],'containsSyntheticMedia':settings['synthetic']}})
    db.update(job['id'],status='scheduled',stage='done',error=None)
