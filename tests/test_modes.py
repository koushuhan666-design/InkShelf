from fixture import *
import zipfile
from PIL import Image
def back(r,method,stamp):
 call('position/'+r['id'],dict(page=2,settings=dict(direction=method,layout='double',light=85),stamp=stamp,closed=True))
r=call('read/lake',{});assert r['detected']=='ltr'
back(r,'rtl',100)
s=call('read/peak',{})
assert s['settings']==dict(direction='rtl',layout='double',light=85)
u=call('read/stars',{})
assert u['settings']==dict(light=85)
back(u,'scroll',200)
assert call('read/lake',{})['settings']['direction']=='rtl'
print('Same work shared, distinct work isolated OK')
for title,mode,h in [('漫画','ltr',140),('日本版','rtl',140),('长图','scroll',500),('日漫 第02卷','rtl',140)]:
 f=base/(title+'.cbz')
 with zipfile.ZipFile(f,'w') as z:
  if title=='日本版':z.writestr('ComicInfo.xml','<ComicInfo><Manga>YesAndRightToLeft</Manga></ComicInfo>')
  for n in range(5):
   buf=io.BytesIO();Image.new('RGB',(100,h if n else 140),'white').save(buf,'PNG');z.writestr(str(n)+'.png',buf.getvalue())
 r=call('local',dict(path=str(f)))
 assert r['detected']==mode,(title,r)
 assert r['settings']==dict(light=85)
 back(r,'vertical',220)
 assert call('local',dict(path=str(f)))['settings']['direction']=='vertical'
 print(title,mode,'direct', 'OK')
