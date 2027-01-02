from fixture import *
import zipfile,threading
from unittest.mock import patch
from PIL import Image
raw=io.BytesIO()
with zipfile.ZipFile(raw,'w') as z:
    for n in range(12):
        page=io.BytesIO()
        im=Image.new('L',(250,340),248)
        im.paste(110,(45,80,195,200));im.save(page,'PNG')
        z.writestr(str(n)+'.png',page.getvalue())
i=call('import',dict(books=(io.BytesIO(raw.getvalue()),'check.cbz'),loc='local',mode='nsfw'))['ids'][0]
for kind in ('cancel','lock'):
    token=call('unlock/'+i,{})['token']
    params=dict(ticket='c'*32,tokens={i:token},samples=[dict(id=i,page=n) for n in range(1,13)])
    done=threading.Event();go=threading.Event();answer=[]
    fn=t.reader.render
    def render(*args,**kwargs):
        if args[1]==2:
            done.set();assert go.wait(8)
        return fn(*args,**kwargs)
    def perform():
        with t.app.test_client() as c:
            r=c.post('/'+t.key+'/tone-suggest',json=params,base_url='http://127.0.0.1:18950',headers={'X-Ink':'inkshelf'})
            answer.append(r.status_code)
    with patch.object(t.reader,'render',side_effect=render) as pages:
        worker=threading.Thread(target=perform)
        worker.start()
        assert done.wait(8)
        assert call('tone-progress',dict(ticket=params['ticket'],cancel=kind=='cancel'))=={'done':1}
        if kind=='lock':call('lock',{i:token})
        go.set();worker.join(8)
        assert answer==[409 if kind=='cancel' else 403] and pages.call_count==2,(answer,pages.call_count)
        assert not t._tone_runs
        print(kind,'passed: discarded partial output')
