from fixture import *
from unittest.mock import patch
from email.parser import BytesParser
from email.policy import default
import zipfile,json
for code in ['moon','eve']:
 token=call('show-cover/'+code,{})['token']
 assert call('cover/'+code+'?cover='+token)==(t.ROOT/'samples'/code/'cover.jpg').read_bytes()
 call('page/'+code+'/1?token='+token,expected=403)
first=t.cover_keys['moon'];second=t.cover_keys['eve']
call('lock',{'moon':first})
assert call('cover/moon?cover='+first)==(t.ROOT/'samples/moon/blur.jpg').read_bytes()
assert call('cover/eve?cover='+second)==(t.ROOT/'samples/eve/cover.jpg').read_bytes()
print('Independent private covers, isolated reader OK')
def wait(i):
 for k in range(240):
  r=t.book(i)
  if r['status'] not in ['排队中','制作中']:
   print(r['status'],r['progress'])
   assert r['status']=='已完成'
   return t.dest(r)/json.loads(r['exports'])[0]['name']
  time.sleep(.2)
 raise Exception('timeout')
def chapter(i,label,start=1,end=4):return dict(id=i,label=label,start=start,end=end)
def build(entries,**kw):
 d=dict(chapters=entries,edition='C',target='mail',mode='ltr',layout='auto',pair='off',trim=False,fill=True,quality=95,title='山野之间')
 return dict(d,**kw)
def upload(file,title):
 d=call('import',dict(books=(io.BytesIO(file.read_bytes()),title),mode='sfw',loc='local'));assert d['ids'],d
 return d['ids'][0]
a,b=chapter('lake','湖心小屋'),chapter('peak','山有回音')
call('collection',build([a,a]),409)
call('collection',build([a,chapter('isle','extra')]),409)
call('collection',build([chapter('lake','bad',1,3)]),409)
call('collection',build([a],send=True,recipient=''),409)
with patch.object(t.kindle_mail,'connect') as con,patch.object(t.kindle_mail,'settings',return_value=dict(sender='sender@example.invalid',recipient='test@example.invalid')),patch.object(t.kindle_mail,'vault') as vault:
 smtp=con.return_value.__enter__.return_value;smtp.esmtp_features={};vault.get_password.return_value='dummy'
 call('collection',build([a,b]))
 call('collection',build([b]),409)
 master=wait('lake')
 assert t.reader.info(master)[0]==8 and [item['page'] for item in t.enrich.parse(master)['toc']]==[1,5]
 con.assert_not_called();vault.get_password.assert_not_called()
 print('combined TOC, no sent mail, no keychain access OK')
 copied=base/'independent.epub';copied.write_bytes(master.read_bytes())
 with zipfile.ZipFile(copied,'a') as z:z.comment=b'external source'
 epub=upload(copied,'合集.epub')
 opts=build([chapter(epub,'山有回音',5,8)],send=True,sender='sender@example.invalid',recipient='test@example.invalid')
 call('collection',dict(opts,recipient='wrong@example.invalid'),409)
 call('collection',opts);selected=wait(epub)
 assert t.reader.info(selected)[0]==4
 with zipfile.ZipFile(selected) as z:
  assert '山有回音' in z.read('nav.xhtml').decode() and '湖心小屋' not in z.read('nav.xhtml').decode()
 assert smtp.sendmail.call_count==1
 msg=BytesParser(policy=default).parsebytes(smtp.sendmail.call_args.args[2])
 # Sending uses the work title. All other content, including page bytes, must be identical.
 from xml.etree import ElementTree as ET
 attachment,=msg.iter_attachments()
 work=t.book(epub)['series'] or t.book(epub)['title']
 assert msg['Subject']==work and attachment.get_filename()==work+'.epub'
 with zipfile.ZipFile(io.BytesIO(attachment.get_payload(decode=True))) as sent,zipfile.ZipFile(selected) as saved:
  assert sent.namelist()==saved.namelist()
  for name in sent.namelist():
   if name not in ('nav.xhtml','book.opf'):
    assert sent.read(name)==saved.read(name)
   else:
    target='.//{*}h1' if name=='nav.xhtml' else './/{*}title'
    mailed=ET.fromstring(sent.read(name));original=ET.fromstring(saved.read(name))
    assert mailed.find(target).text==work
    original.find(target).text=work
    assert ET.tostring(original)==ET.tostring(mailed)
 print('EPUB chapter 2 only, recipient validation and mock SMTP OK')
 multi=base/'multi.zip'
 with zipfile.ZipFile(multi,'w') as z:
  for j,code in enumerate(['isle','lake','peak'],1):
   with zipfile.ZipFile(t.ROOT/'samples'/code/'sample.cbz') as f:
    for name in f.namelist():z.writestr('chapter%d/'%j+name,f.read(name))
 i=upload(multi,'test.zip')
 call('collection',build([chapter(i,'首章',1,4),chapter(i,'尾章',9,12)]))
 final=wait(i)
 assert t.reader.info(final)[0]==8 and t.enrich.parse(final)['toc']==[{'page':1,'title':'首章'},{'page':5,'title':'尾章'}]
 assert smtp.sendmail.call_count==1
 print('ZIP nonconsecutive chapter selection passed')
