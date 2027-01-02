"""Exercise real size-limited EPUB outputs without sending mail or using personal assets."""
from fixture import *
import json,zipfile,errno
from unittest.mock import patch
import numpy as np
from PIL import Image
rng=np.random.default_rng(20)
def comic():
    raw=io.BytesIO()
    with zipfile.ZipFile(raw,'w') as z:
        for k in range(4):
            data=io.BytesIO()
            Image.fromarray(rng.integers(0,256,(640,480),dtype='uint8')).save(data,'PNG')
            z.writestr(str(k)+'.png',data.getvalue())

    return io.BytesIO(raw.getvalue())

def wait(i,expected='已完成'):
    for _ in range(1200):
        b=t.book(i)
        if b['status'] not in ('制作中','排队中'):
            assert b['status']==expected,b['progress']
            return json.loads(b['exports'])
        time.sleep(.08)
    raise AssertionError('timeout')

def exercise(private):
    i=call('import',dict(books=(comic(),'demo.cbz'),mode='nsfw' if private else 'sfw',loc='local'))['ids'][0]
    token=call('unlock/'+i,{})['token'] if private else ''
    req=dict(edition='C',mode='rtl',layout='auto',pair='off',quality=95,trim=False,fill=True,target='web',
             chapters=[dict(id=i,start=1,end=4,label='demo')],title='Test',tokens={i:token})
    def build(**values):
        preview=call('preview/open',{})['token']
        call('collection',dict(req,previewToken=preview,**values))
        return wait(i)
    original=build()[0]
    cap=int(original['size']*.94)
    with patch.dict(t.epub_limit.CAPS,web=cap):
        small,old=build()
        assert small['master'] and old==original and small['size']<=cap
        assert small['pages']==4 and small['recipe']['options']['strategy']=='compress'
    cap=1_000_000+int(original['size']*.39)
    with patch.dict(t.epub_limit.CAPS,mail=cap):
        exports=build(target='mail',quality=85,strategy='split')
    full=exports[0];parts=[r for r in exports if r['batch']==full['batch'] and not r['master']]
    assert full['pages']==4 and len(parts)>1 and sum(f['pages'] for f in parts)==4
    assert all(f['size']<=cap for f in parts)
    for f in exports:
        a=t.output_asset(t.book(i),f)
        assert t.verified(a,f['digest']) and t.reader.info(a)[0]==f['pages']
    ref={k:full[k] for k in ('name','digest','selection')}
    with patch.object(t.vault,'copyin',side_effect=OSError(errno.ENOSPC,'private path')):
        call('collection',dict(req,replace=ref))
        assert wait(i,'失败')==exports
        msg=t.book(i)['progress']
        assert '保存成品' in msg and '空间不足' in msg and 'private path' not in msg
    with patch.object(t.engine,'validate',side_effect=ValueError('private path')):
        call('collection',req)
        assert wait(i,'失败')==exports
        assert '校验主文件' in t.book(i)['progress'] and 'private path' not in t.book(i)['progress']
    print('Master, recompression, ordered parts, rollback and safe failure messages passed',private)

with patch.object(t.kindle_mail,'deliver',side_effect=AssertionError('No real mail')) as mail:
    exercise(False);exercise(True)
    mail.assert_not_called()
