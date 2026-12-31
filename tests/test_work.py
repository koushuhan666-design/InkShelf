from fixture import *
from PIL import Image
import zipfile
s=t.ROOT/'samples'
def upload(file,title):
 d=call('import',dict(books=(io.BytesIO(file.read_bytes()),title),mode='sfw',loc='local'));assert d['ids'],d
 return d['ids'][0]
a=upload(s/'isle/sample.cbz','漫游 第1话.zip')
with zipfile.ZipFile(s/'isle/sample.cbz') as z:
 for i in range(1,5):
  (base/f'C{i}.jpg').write_bytes(z.read(f'{i:02}.jpg'))
t.engine.publish(base,[dict(size=(840,1176)) for _ in range(4)],'C','demo',False)
b=upload(base/'demo.epub','漫游 第1话.epub')
c=upload(s/'lake/sample.cbz','漫游 第1话.cbz')
d=upload(s/'peak/sample.cbz','漫游 第10话.cbz')
def listing():return {x['id']:x for x in call('books')['books']}
v=listing()
print([(v[i]['series'],v[i]['title'],v[i]['variant'][:6]) for i in (a,b,c,d)])
assert v[a]['variant']==v[b]['variant']!=v[c]['variant'] and v[a]['series']==v[d]['series']=='漫游'
call('pair/'+a,dict(target=''));v=listing();assert v[a]['variant']!=v[b]['variant']
call('pair/'+a,dict(target=b));v=listing();assert v[a]['variant']==v[b]['variant']
call('describe/'+a,dict(ids=[a,b,c,d],cover=c,author='A',name='试验',summary='description'));v=listing();assert v[c]['info']['front'] and v[d]['series']=='试验'
assert call('books?mode=nsfw')['books'][0]['series']!='试验'
print('pairing and metadata OK')
r=call('read/'+a,{});k=r['id'];print('opening original',r['pages'],r['settings'])
assert not t.enrich.upscale.cache_info().currsize
for method in ['anime','fast','balanced']:
 im=Image.open(io.BytesIO(call('enhance/'+k+'/1/'+method)))
 print(method,im.size,im.getpixel((580,1000)))
 assert im.size==(1680,2352) and im.mode=='RGB'
call('position/'+k,dict(page=2,stamp=80,closed=True,settings=dict(layout='double'),frac=.27))
r=call('read/'+b,{});assert r['page']==1 and r['settings']=={'layout':'double','direction':'auto'}
r=call('read/'+a,{});assert r['page']==2 and r['frac']==.27
print('independent position, shared settings OK')
with zipfile.ZipFile(s/'isle/sample.cbz') as original,zipfile.ZipFile(s/'lake/sample.cbz') as changed:
 for j in range(3):
  f=base/('copy%d.zip'%j)
  with zipfile.ZipFile(f,'w') as z:
   for n in range(1,5):
    name='%02d.jpg'%n
    z.writestr(name,(changed if j==0 and n==3 else original).read(name))
   z.comment=str(j).encode()
  book=upload(f,'试验 第%d话.zip'%(2 if j==1 else 1))
  v=listing()
  assert (v[book]['variant']==v[b]['variant'])==(j==2),j
print('single interior change, different chapter number, same chapter repack OK')
