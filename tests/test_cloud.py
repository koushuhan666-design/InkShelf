"""Synthetic samples and mock services only. Never touch a real keychain or API."""
from fixture import *
from unittest.mock import patch
import requests,json,base64

def add(code,mode):
    content=(t.ROOT/'samples'/code/'sample.cbz').read_bytes()
    return call('import',dict(books=(io.BytesIO(content),'12345.zip'),mode=mode,loc='local'))['ids'][0]

a=add('lake','sfw')
b=add('peak','nsfw')
data=dict(provider='custom',model='sample',base='https://service.example.invalid/v1',enabled=True)
target={k:data[k] for k in ('provider','model','base')}
params=dict(unmatched=True,fallback=True,target=target)
key='fixtureOnly'
store={}
with patch.object(t.kindle_mail,'vault') as vault,patch.object(requests,'Session') as session:
    vault.get_password.side_effect=lambda s,u:store.get((s,u))
    vault.set_password.side_effect=lambda s,u,p:store.update({(s,u):p})
    vault.delete_password.side_effect=lambda s,u:store.pop((s,u))
    call('vision-settings',data,409)
    for base in ['http://example.invalid','https://example.invalid?key=x','https://localhost','https://127.0.0.1','https://example.invalid/v1/chat/completions','https://example.invalid#fragment']:
        call('vision-settings',dict(data,base=base,apiKey=key),409)
    assert not store
    conf=call('vision-settings',dict(data,apiKey=key))
    assert key not in json.dumps(conf) and conf['keySaved'] and key not in (t.HOME/'vision.json').read_text()
    assert call('vision-settings')==conf
    call('vision-settings',dict(data,base='https://second.example.invalid/v1'),409)
    call('vision-settings',dict(data,provider='openai'),409)
    post=session.return_value.__enter__.return_value.post
    post.return_value.status_code=200
    post.return_value.json.return_value={'choices':[{'message':{'content':json.dumps(dict(original_title='海辺の手紙',title='海边来信',certainty='clear'))}}]}
    assert call('first-title/'+a,params)['name']=='海边来信'
    assert post.call_count==1
    args,kwargs=post.call_args
    assert args==(target['base']+'/chat/completions',) and kwargs['allow_redirects'] is False
    assert kwargs['headers']['Authorization']=='Bearer '+key
    content=kwargs['json']['messages'][0]['content']
    assert len(content)==2 and '12345.zip' not in str(content)
    assert base64.b64decode(content[1]['image_url']['url'].split(',')[1]).startswith(b'\xff\xd8')
    post.reset_mock()
    call('vision-consent/'+b,params,403)
    uri=b+'?token='+call('unlock/'+b,{})['token']
    def approve():return dict(params,consent=call('vision-consent/'+uri,params)['ticket'])
    with patch.object(t.reader,'render') as render:
        call('first-title/'+uri,params,403)
        call('first-title/'+uri,dict(params,consent='fake'),403)
        ticket=approve()
        with patch.object(t.time,'monotonic',return_value=time.monotonic()+130):call('first-title/'+uri,ticket,403)
        ticket=approve()
        call('vision-settings',data)
        call('first-title/'+uri,ticket,403)
        render.assert_not_called()
    post.assert_not_called()
    ticket=approve()
    call('first-title/'+uri,ticket)
    call('first-title/'+uri,ticket,403)
    assert post.call_count==1
    post.return_value.status_code=302
    ticket=approve()
    call('first-title/'+uri,ticket,409)
    call('first-title/'+uri,ticket,403)
    assert post.call_count==2
    call('edit/'+a,dict(title='book',series='',mode='nsfw'))
    call('first-title/'+a,params,403)
    assert post.call_count==2
    call('vision-settings',dict(data,forget=True))
    assert not store and not call('vision-settings')['enabled']
    for provider,model,url in [('openai','gpt-5.4-mini','https://api.openai.com/v1'),('deepseek','deepseek-flash','https://api.deepseek.com')]:
        config=call('vision-settings',dict(data,provider=provider,model=model,apiKey=key))
        assert config['base']==url
        params['target']=t.vision_target(config)
        call('first-title/'+uri,approve(),409)
        assert post.call_args.args[0]==url+'/chat/completions'
    assert len(store)==2
print('Mock cloud endpoints, credentials, opt-in, reclassification, expiry, single-use consent, no redirects passed')

with patch.object(t.kindle_mail,'vault') as vault,patch.object(requests,'Session') as session:
    config=dict(enabled=True,provider='local',host='10.0.0.3',port=1234,model='sample')
    for host in ['https://example.invalid','8.8.8.8','0.0.0.0','169.254.169.254','172.32.0.1','bad:1234']:
        call('vision-settings',dict(config,host=host),409)
    endpoint=session.return_value.__enter__.return_value
    endpoint.get.return_value.status_code=200
    endpoint.get.return_value.json.return_value={'data':[{'id':'sample'}]}
    call('vision-models',config)
    assert endpoint.get.call_args.args[0]=='http://10.0.0.3:1234/v1/models'
    endpoint.post.assert_not_called()
    conf=call('vision-settings',config)
    params['target']=t.vision_target(conf)
    call('first-title/'+uri,params,403)
    endpoint.post.assert_not_called()
    endpoint.post.return_value.status_code=401
    call('first-title/'+uri,approve(),409)
    assert endpoint.post.call_args.args[0]=='http://10.0.0.3:1234/v1/chat/completions'
    assert not endpoint.post.call_args.kwargs['headers']
    disabled=call('vision-settings',dict(config,enabled=False))
    assert disabled['model']=='sample' and not disabled['enabled']
    call('first-title/'+uri,params,409)
    assert endpoint.post.call_count==1
    vault.get_password.assert_not_called()
print('LAN settings, remote consent, key isolation and disabled switch with a saved model passed')
