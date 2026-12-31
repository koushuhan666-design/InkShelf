from fixture import *
from unittest.mock import patch,Mock
import cover_vlm as c
import subprocess
preset=dict(enabled=True,model="sample-vision",managed=True,host='127.0.0.1',port=1234,provider='local')
params=dict(unmatched=True,fallback=True)
before=call('vision-settings')
assert before['autoUnload'] and before['unloadSeconds']==180 and not before['enabled'] and not before['model']
a=call('import',dict(books=(io.BytesIO((t.ROOT/'samples/lake/sample.cbz').read_bytes()),'test.zip'),mode='sfw',loc='local'))['ids'][0]
with patch.object(c,'recognize',return_value=dict(verified=True,title='测试书名')) as mock:
 for delay in [None,0,60,180,300,600]:
    conf=call('vision-settings',dict(preset,autoUnload=delay is not None,unloadSeconds=delay if delay is not None else 600))
    assert call('vision-settings')==conf
    call('first-title/'+a,params)
    assert mock.call_args.kwargs['unload_seconds']==delay
 for bad in (False,'0',59,-1,1,3600):
    call('vision-settings',dict(preset,unloadSeconds=bad),409)
 for ctx in [dict(provider='local',host='10.1.1.1'),dict(provider='openai'),dict(port=1235),dict(model='other',managed=False)]:
    result=call('vision-settings',dict(preset,**ctx,enabled=False,autoUnload=False,unloadSeconds=0))
    assert result['unloadSeconds']==600 and result['autoUnload']
with patch.object(c.subprocess,'run') as run:
 for delay in [None,0,60,180,300,600]:
    c.load_preset('fixture',delay,'sample-vision')
    command=run.call_args.args[0]
    if delay is None:assert '--ttl' not in command
    else:assert command[command.index('--ttl')+1]==str(delay or 60)
 assert not c.release_preset("sample-vision")
with patch.object(c,'installed',return_value={"sample-vision":{}}),patch.object(c,'lms_data',return_value={'running':True,'port':1234}),patch.object(c,'active_models') as ps,patch.object(c,'wait_for_service',return_value=True),patch.object(c.subprocess,'run') as run,patch.object(c,'read_title') as read:
 for status in ['ok','failure','preloaded']:
    ps.return_value={"sample-vision":'external'} if status=='preloaded' else {}
    run.reset_mock()
    read.side_effect=RuntimeError() if status=='failure' else None
    read.return_value=dict(verified=True,title='测试书名')
    item=c.recognize(None,port=1234,model="sample-vision",managed=True,unload_seconds=0)
    assert item['verified']==(status!='failure')
    if status=='preloaded':
        run.assert_not_called()
        assert read.call_args.args[4]=='external'
    else:
        commands=[args[0] for args,kwargs in run.call_args_list]
        assert [cmd[1] for cmd in commands]==['load','unload']
        alias=commands[0][commands[0].index('--identifier')+1]
        assert alias!="sample-vision" and commands[1]==[str(c.LMS),'unload',alias] and read.call_args.args[4]==alias
 with patch.object(c,'models',return_value=['other']):
    c.recognize(None,port=1234,model='other',unload_seconds=0);run.assert_not_called()
with patch.object(c,'LMS',Mock()),patch.object(c,'lms_data') as cli,patch.object(c,'models',return_value=[]),patch.object(c,'load_preset') as loader:
 cli.side_effect=lambda *args: [dict(type='llm',vision=True,modelKey='vision'),dict(type='llm',vision=False,modelKey='text')] if args[0]=='ls' else []
 out=call('vision-models',dict(host='127.0.0.1',port=1234))
 assert [v['id'] for v in out['installed']]==['vision'] and not out['installed'][0]['loaded']
 loader.assert_not_called()
 cli.reset_mock()
 assert call('vision-models',dict(host='10.0.0.4',port=1234))=={'models':[]}
 cli.assert_not_called()
with patch.object(c,'installed',return_value={'vision':{}}),patch.object(c,'lms_data',return_value={'running':False}),patch.object(c,'active_models',return_value={}),patch.object(c,'wait_for_service',return_value=True),patch.object(c.subprocess,'run') as run,patch.object(c,'read_title',return_value=dict(verified=True)):
 assert c.recognize(None,port=1234,model='vision',managed=True,unload_seconds=60)['verified']
 cmd=[args[0] for args,kwargs in run.call_args_list]
 assert cmd[0][1:3]==['server','start'] and cmd[0][-1]=='127.0.0.1'
 assert cmd[1][1:3]==['load','vision'] and cmd[1][cmd[1].index('--ttl')+1]=='60'
print('Installed vision list with empty HTTP list, no side effects, service autostart, key isolation, timers, reuse and cleanup passed')
