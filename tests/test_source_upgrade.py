import tempfile, unittest, shutil, subprocess
from pathlib import Path
from unittest.mock import patch, Mock
from worker.source_tools import canonical_pin, ready_source, unique_sources
from worker.original_audio import extract_original, duration
from worker.providers import ig_discovery
from worker.service import discover_pins, dispatch

class SourceTests(unittest.TestCase):
    def test_instagram_pin(self):
        self.assertEqual(canonical_pin('instagram','https://www.instagram.com/science.explained.easy/?cnvx=test'),('science.explained.easy','https://www.instagram.com/science.explained.easy/'))
    def test_youtube_pin(self):
        self.assertEqual(canonical_pin('youtube','https://www.youtube.com/@MeanwhileMayank/shorts?x=1')[0],canonical_pin('youtube','@meanwhilemayank')[0])
    def test_bad_pin(self):
        for p,u in [('instagram','https://example.com/foo'),('instagram','https://instagram.com/reel/foo/'),('youtube','https://youtube.com/watch?v=x')]:
            with self.assertRaises(ValueError): canonical_pin(p,u)
    def test_ready(self):
        self.assertFalse(ready_source({'platform':'youtube','rights':True})); self.assertFalse(ready_source({'platform':'instagram','media_id':'x','rights':False})); self.assertTrue(ready_source({'platform':'instagram','media_id':'x','rights':True})); self.assertTrue(ready_source({'platform':'youtube','object_path':'b2:tray/a.mp3','rights':True}))
    def test_unique(self):
        self.assertEqual(len(unique_sources([{'id':'a'},{'id':'a'}])),1)
    @patch('worker.providers.env',return_value='owner')
    @patch('worker.providers.graph')
    def test_discovery_pages(self,g,_):
        def row(i): return {'id':i,'media_type':'VIDEO','media_product_type':'REELS','permalink':'https://www.instagram.com/reel/'+i,'timestamp':'2026-01-01'}
        g.side_effect=[{'business_discovery':{'media':{'data':[row('1')],'paging':{'next':'next','cursors':{'after':'cursor'}}}}},{'business_discovery':{'media':{'data':[row('1'),row('2')]}}}]
        self.assertEqual([x['id'] for x in ig_discovery('science.explained.easy')],['ig:1','ig:2']); self.assertIn('.after(cursor)',g.call_args.kwargs['fields'])
    @patch('worker.service.instagram_import')
    def test_upgrade_no_duplicate(self,imp):
        imp.return_value=[{'id':'ig:1','platform':'instagram','media_id':'1'}]
        db=Mock(); settings={'pins':[{'platform':'instagram','handle':'test','url':'https://www.instagram.com/test/','auth':'authorized'}],'auto_calendar':False}; db.settings.return_value=settings; db.all.return_value=[{'id':'igm:1','platform':'instagram','rights':False}]
        self.assertEqual(discover_pins(db,settings,True),1)
        db.req.assert_any_call('PATCH','sources',{'id':'eq.igm:1'},{'media_id':'1','rights':True})
        self.assertFalse(any(c.args[:2]==('POST','sources') for c in db.req.call_args_list))
    @patch('worker.service.tray.files',return_value=[{'name':'tray/a.mp3'}])
    @patch('worker.service.DB')
    def test_bind(self,D,_):
        db=D.return_value; db.settings.return_value={}; db.source.return_value={'id':'yt:1','platform':'youtube'}; db.all.side_effect=[[],[{'id':'tray:1','platform':'tray'}],[]]
        self.assertTrue(dispatch({'op':'tray_bind','id':'yt:1','name':'tray/a.mp3','rights':True},None)['ok'])
        db.req.assert_any_call('PATCH','sources',{'id':'eq.yt:1'},{'object_path':'b2:tray/a.mp3','rights':True})
    @patch('worker.service.DB')
    def test_bind_no_rights(self,D):
        D.return_value.settings.return_value={}
        with self.assertRaises(ValueError): dispatch({'op':'tray_bind','id':'yt:1','name':'tray/a.mp3','rights':False},None)

@unittest.skipUnless(shutil.which('ffmpeg') and shutil.which('ffprobe'),'FFmpeg required')
class AudioTests(unittest.TestCase):
    def test_original_audio_timing(self):
        with tempfile.TemporaryDirectory() as td:
            src=Path(td)/'source.wav'; dst=Path(td)/'audio.mp3'
            subprocess.run(['ffmpeg','-v','error','-f','lavfi','-i','sine=frequency=440:duration=1','-af','apad=pad_dur=1','-ac','2',str(src)],check=True)
            extract_original(src,dst); self.assertLess(abs(duration(dst)-duration(src)),.15)
            import json
            info=json.loads(subprocess.check_output(['ffprobe','-v','error','-show_streams','-of','json',str(dst)])); self.assertEqual(info['streams'][0]['channels'],2)
            with self.assertRaises(ValueError): extract_original(src,Path(td)/'reject.mp3',max_seconds=1)
            self.assertFalse((Path(td)/'reject.mp3').exists())

class ArchiveTests(unittest.TestCase):
    def test_rolling_capacity(self):
        from worker.source_tools import calendar_capacity
        self.assertEqual(calendar_capacity([{'status':'queued'}]*299+[{'status':'published'}]*900),1)
        self.assertEqual(calendar_capacity([{'status':'held'}]*301),0)
    @patch('worker.job_media.tray.upload_file')
    @patch('worker.job_media.tray.files')
    def test_archive(self,files,upload):
        from worker.job_media import archive,is_generated
        with tempfile.TemporaryDirectory() as td:
            p=Path(td)/'a.mp3';p.write_bytes(b'123');files.return_value=[]
            name=archive(12,1,'audio',p); self.assertEqual(name,'tray/generated/12/1-audio-a665a45920422f9d417e.mp3');self.assertTrue(is_generated(name));upload.assert_called_once()
            files.return_value=[{'name':name,'size':3}];self.assertEqual(archive(12,1,'audio',p),name);upload.assert_called_once()
            files.return_value=[{'name':name,'size':4}]
            with self.assertRaises(ValueError):archive(12,1,'audio',p)
