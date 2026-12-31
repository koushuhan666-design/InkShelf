"""Regression cases for user defaults, failed migrations and version-specific reading."""
from fixture import *
import json
from unittest.mock import patch
import requests
prefs=call('books')['defaults']
assert not prefs['review'] and prefs['sr']=='anime' and prefs['direction']=='auto'
chosen=dict(prefs,version='original',review=True,mode='ltr',pair='off',direction='vertical',sr='balanced')
call('workflow',chosen)
assert call('books')['readerVersion']=='original' and call('books')['defaults']['review']
for bad in [dict(sr='other'),dict(review='false'),dict(version=''),dict(quality=0)]:
    call('workflow',dict(chosen,**bad),400)
assert not call('vision-settings')['manualAI']
call('vision-settings',dict(provider='local',enabled=False,manualAI=True,model='sample'))
assert call('books')['manualAI']
call('archive-login',{},404)
with patch.object(requests,'post') as post:
    post.return_value.json.return_value=dict(data=[dict(name='あおい',name_cn='',platform='漫画',id=1),dict(name='測試',platform='漫画',id=2)])
    items=call('catalogue',dict(query='test'))['items']
    assert items[0]['untranslated'] and items[1]['name']=='测试'
i=call('import',dict(books=(io.BytesIO((t.ROOT/'samples/isle/sample.cbz').read_bytes()),'demo.cbz'),loc='local',mode='sfw',series='series'))['ids'][0]
b=t.book(i);folder=t.folder(b)
assert call('read/'+i,{})['settings']['direction']=='vertical'
call('collection',dict(chapters=[dict(id=i,start=1,end=4,label='test')],title='book',
                       edition='C',mode='ltr',pair='off',layout='auto',quality=95,target='web'))
for _ in range(300):
    if t.book(i)['status'] not in ('制作中','排队中'):break
    time.sleep(.1)
record=json.loads(t.book(i)['exports'])[0]
read=dict(output=record['name']);r=call('read/'+i,read)
call('position/'+r['id'],dict(page=2,stamp=100,settings=dict(layout='double',direction='rtl'),closed=True))
for payload in [read,{}]:
    opts=call('read/'+i,payload)['settings']
    assert opts['layout']=='double' and opts['direction']=='rtl'
def available():
    return next(b for b in call('books')['books'] if b['id']==i)['exports'][0]['available']
assert available()
path=folder/record['name'];away=base/'moved.epub';path.rename(away)
assert not available()
change=dict(title='test',mode='nsfw',series='series')
call('edit/'+i,change,409)
assert not t.book(i)['private'] and (folder/'original.cbz').exists()
assert call('read/'+i,{})['pages']==4 and call('cover/'+i)
away.rename(path)
call('edit/'+i,change)
assert t.book(i)['private'] and not (folder/'original.cbz').exists()
print('Saved defaults, disabled archive, titles, reader layout, missing export preflight and retry passed')
