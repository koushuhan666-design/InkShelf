from fixture import *
from unittest.mock import patch,MagicMock
import kindle_collections as kc,vault
q=kc.Queue(t.sql,t.HOME)
name='测试作品'
stem=name+'-C-123456789abc'
def job():return t.sql('select * from archive_jobs')[0]
q.accepted('lake',stem,name);q.accepted('lake',stem,name);q.accepted('lake','ignored','')
assert len(q.listing())==1
p=MagicMock()
with patch.object(kc,'guard'),patch.object(kc,'archive',side_effect=kc.Wait('入库中')):
 q.step(job(),p);assert job()['state']=='waiting'
with patch.object(kc,'archive',side_effect=kc.Login):
 q.step(job(),p);assert job()['state']=='login'
with patch.object(q,'start'):
 call('archive-retry',dict(id=job()['id']),404);q.retry(job()['id']);assert job()['state']=='waiting'
with patch.object(kc,'guard'),patch.object(kc,'dialog',return_value=MagicMock()),patch.object(kc,'selections') as choose,patch.object(kc,'create') as new,patch.object(kc,'only') as save:
 hit=MagicMock();hit.is_checked.side_effect=[False,True,True,True]
 choose.side_effect=[None,hit,hit,hit]
 new.side_effect=lambda page,box,folder,reserve:reserve()
 q.step(job(),p)
 assert job()['state']=='done' and new.call_count==1 and hit.check.call_count==1 and save.return_value.click.call_count==1
 q.step(job(),p)
 assert new.call_count==1 and hit.check.call_count==1 and save.return_value.click.call_count==1
 q.accepted('lake',stem+'-邮件-第02册',name)
 other=t.sql('select * from archive_jobs where state="waiting"')[0]
 choose.side_effect=[None];q.step(other,p)
 assert new.call_count==1
 assert t.sql('select state from archive_jobs where id=?',other['id'])[0]['state']=='waiting'
 assert all('archives' not in b for b in call('books')['books'])
assert not kc.safe_url('https://example.org/hz/mycd/') and kc.safe_url(kc.DOCS)
assert vault.Index(t.HOME).db.execute('select count(*) from archive_jobs').fetchone()[0]==2
print('PASS dedup, waiting, login, retry, exact group, create once, add, verify, no repeat on existing, persistence')
