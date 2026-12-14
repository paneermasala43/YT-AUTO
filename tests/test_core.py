import unittest,datetime as dt,tempfile,subprocess
from pathlib import Path
from unittest.mock import patch
from worker.core import calendar,validate_settings,parse
from worker.providers import youtube_import,instagram_import
class CalendarTests(unittest.TestCase):
    def settings(self): return {'daily':3,'times':['09:15','14:40','20:25'],'timezone':'Asia/Kolkata','order':'oldest','lead_minutes':120,'monthly_jobs':100,'enabled':False}
    @patch('worker.core.now',return_value=dt.datetime(2026,12,10,tzinfo=dt.timezone.utc))
    def test_300(self,_):
        sources=[{'id':str(i),'published_at':f'{i:03}'} for i in range(300)]; rows=calendar(sources,[],'2026-12-11',self.settings()); self.assertEqual(len(rows),300); self.assertEqual(rows[0]['source_id'],'0'); self.assertEqual(rows[0]['publish_at'],'2026-12-11T03:45:00+00:00'); self.assertEqual(len(set(r['publish_at'] for r in rows)),300); self.assertEqual(len(calendar(sources,rows,'2026-12-11',self.settings())),0)
    @patch('worker.core.now',return_value=dt.datetime(2026,12,10,tzinfo=dt.timezone.utc))
    def test_newest(self,_):
        s=self.settings();s['order']='newest'; rows=calendar([{'id':'a','published_at':'2025'},{'id':'b','published_at':'2026'}],[],'2026-12-11',s);self.assertEqual(rows[0]['source_id'],'b')
    def test_limit(self):
        s=self.settings();s['daily']=4
        with self.assertRaises(ValueError):validate_settings(s)
    def test_disclosure(self):
        s=self.settings();s['enabled']=True
        with self.assertRaises(ValueError):validate_settings(s)
    @patch('worker.providers.yt_query')
    def test_youtube_pagination(self,m):
        m.side_effect=[{'items':[{'contentDetails':{'relatedPlaylists':{'uploads':'U'}}}]},{'items':[{'contentDetails':{'videoId':'a'}}],'nextPageToken':'next'},{'items':[{'contentDetails':{'videoId':'b'}}]},{'items':[{'id':'a','contentDetails':{'duration':'PT1M'},'snippet':{'title':'a','publishedAt':'2026-01-01'}},{'id':'b','contentDetails':{'duration':'PT4M'},'snippet':{'title':'b','publishedAt':'2026-01-01'}}]}]; rows=youtube_import('https://www.youtube.com/@example/shorts');self.assertEqual([x['id'] for x in rows],['yt:a']);self.assertEqual(m.call_count,4)
    @patch('worker.providers.graph')
    @patch('worker.providers.env',return_value='123')
    def test_instagram_pagination(self,_,m):
        m.side_effect=[{'username':'example'},{'data':[{'id':'a','media_type':'VIDEO','media_product_type':'REELS','permalink':'https://www.instagram.com/reel/a/','timestamp':'2026-01-01'}],'paging':{'next':'next','cursors':{'after':'a'}}},{'data':[{'id':'b','media_type':'VIDEO','media_product_type':'REELS','permalink':'https://www.instagram.com/reel/b/','timestamp':'2026-01-02'}]}];self.assertEqual(len(instagram_import('https://instagram.com/example/')),2)
if __name__=='__main__':unittest.main()
