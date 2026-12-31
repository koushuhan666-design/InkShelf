import os,sys,tempfile,io,time,hashlib
from pathlib import Path
temp=tempfile.TemporaryDirectory()
base=Path(temp.name).resolve()
os.environ['INKSHELF_COMMUNITY_HOME']=str(base/'QA')
sys.path.insert(0,str(Path(os.environ["APP"])/"Contents/Resources"))
import server as t
assert t.HOME==base/"QA"; t.init(os.urandom(32))
t.port=18950
client=t.app.test_client()
def call(path,body=None,expected=200):
    args=dict(base_url='http://127.0.0.1:18950',headers={'X-Ink':'inkshelf'})
    uri='/'+t.key+'/'+path
    if body is None:r=client.get(uri,**args)
    elif 'books' in body:r=client.post(uri,data=body,**args)
    else:r=client.post(uri,json=body,**args)
    assert r.status_code==expected,(path,r.status_code,r.data[:160])
    return r.json if r.is_json else r.data

assert call('books')['books']==[] and call('books?mode=nsfw')['books']==[]
assert t.active()['id']=='local' and len(call('books')['locations'])==1
assert call('recipient')==dict(address='')
assert 'archive_login' not in t.app.view_functions and not hasattr(t,'archives')
call('prefs',dict(demos=True))
