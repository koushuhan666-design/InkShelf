"""The model list and the catalogue never receive a page. Use synthetic inputs only."""
from fixture import *
from unittest.mock import patch,MagicMock
import cover_vlm, requests, json

unset=call('vision-settings')
assert not unset['enabled'] and not unset['autoSfw'] and not unset['autoNsfw']
i=call('import',dict(books=(io.BytesIO((t.ROOT/'samples/isle/sample.cbz').read_bytes()),'10001.zip'),mode='nsfw',loc='local'))['ids'][0]
with patch.object(requests,'post') as post,patch.object(t.reader,'render') as render,patch.object(cover_vlm,'session') as session:
    post.return_value.json.return_value=dict(data=[dict(name='sample',nsfw=True,id=12,platform='漫画')])
    assert not call('catalogue',dict(query='10001'))['items']
    assert len(call('catalogue',dict(query='10001',private=True))['items'])==1
    assert post.call_args.kwargs['json']['keyword']=='10001'
    assert set(post.call_args.kwargs['json'])=={'keyword','filter'}
    payload=dict(enabled=True,port=13579,model='',autoNsfw=True,autoSfw=False)
    call('vision-settings',payload)
    assert not call('vision-settings')['enabled']
    assert call('books?mode=nsfw')['autoQueries']==dict(sfw=False,nsfw=True)
    params=dict(unmatched=True,fallback=True)
    path='first-title/'+i
    call(path,params,403)
    token=call('unlock/'+i,{})['token']
    uri=path+'?token='+token
    call(uri,params,409)
    render.assert_not_called();session.assert_not_called()
    for value in [0,True,65536,'127.0.0.1','https://example.invalid',t.port]:
        call('vision-models',dict(port=value),409)
    session.assert_not_called()
    endpoint=session.return_value.__enter__.return_value
    endpoint.get.return_value.status_code=302
    call('vision-models',dict(port=13579),409)
    endpoint.get.return_value.status_code=200
    endpoint.get.return_value.json.return_value={'data':[{'id':'sample-local'}]}
    assert call('vision-models',dict(port=13579))=={'models':['sample-local']}
    assert endpoint.get.call_args.args[0]=='http://127.0.0.1:13579/v1/models'
    assert endpoint.get.call_args.kwargs['allow_redirects'] is False
    render.assert_not_called();endpoint.post.assert_not_called()
    call('vision-settings',dict(payload,model='sample-local'))
    call(uri,{},400)
    render.assert_not_called()
    from PIL import Image
    render.return_value=Image.new('RGB',(30,40),'white')
    endpoint.post.return_value.status_code=200
    item=dict(title='海边来信',original_title='海辺の手紙',certainty='clear')
    endpoint.post.return_value.json.return_value={'choices':[{'message':{'content':json.dumps(item)}}]}
    assert call(uri,params)==dict(name='海边来信',original='海辺の手紙')
    assert t.book(i)['title']=='10001'
    assert render.call_count==1 and render.call_args.args[1]==1
    assert endpoint.post.call_count==2
    for args,kw in endpoint.post.call_args_list:
        assert args[0]=='http://127.0.0.1:13579/v1/chat/completions'
        assert kw['json']['model']=='sample-local' and kw['allow_redirects'] is False
    endpoint.post.return_value.status_code=302
    call(uri,params,409)
    endpoint.post.return_value.status_code=200
    endpoint.post.return_value.json.return_value={'choices':[{'message':{'content':'{}'}}]}
    call(uri,params,409)
    endpoint.get.side_effect=requests.ConnectionError()
    call(uri,params,409)
    assert t.book(i)['title']=='10001'
    call('lock',{i:token});call(uri,params,403)
with cover_vlm.session() as s:assert not s.trust_env
print('Optional settings, isolated shelves, private grants, text search, page one, offline and uncertain result passed')
