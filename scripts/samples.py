"""Draw fictional sample covers and print test charts from scratch."""
import io, json, zipfile, sys
from pathlib import Path
from PIL import Image, ImageFilter
ROOT=Path(sys.argv[1])
def preview(img,blur):
    img=img.copy()
    if blur:
        img=img.resize((5,7),Image.Resampling.BOX).resize((240,336),Image.Resampling.BICUBIC).filter(ImageFilter.GaussianBlur(20))
    else:img.thumbnail((560,780))
    buf=io.BytesIO()
    img.save(buf,'JPEG',quality=89)
    return buf

from PIL import ImageDraw, ImageFont, ImageChops
import random,math
S=ROOT/'samples';S.mkdir(exist_ok=True)
catalog=[
('isle','海边来信','岛屿手记',0,'POSTCARDS   FROM   THE   SEA','#eee6ce','#db6445','#719799','#235b63','#123744'),
('stars','星轨','夜行记',0,'THE   CELESTIAL   ARCHIVE','#172842','#f6bd71','#5e779c','#334766','#0a1726'),
('peak','山有回音','山野之间',0,'ECHOES   IN   THE   HILLS','#e5deba','#cd572b','#91a187','#487268','#133f3d'),
('dune','沙丘列车','远方慢车',0,'DESERT   EXPRESS','#edac72','#f7e4b9','#cc6e43','#994e3d','#4b3233'),
('lake','湖心小屋','山野之间',0,'A   CABIN   BY   THE   LAKE','#c3d2c9','#fff1c6','#8aa8a6','#457579','#173839'),
('moon','月光航线','夜行记',1,'A   VOYAGE   BY   MOONLIGHT','#3a365b','#eeb597','#a07c9b','#65587b','#191e34'),
('eve','落日观测所','岛屿手记',1,'SUNSET   OBSERVATORY','#eba677','#fae9b7','#cc7551','#904039','#46293a')]
def font(sz,face='Songti.ttc'):
    if sys.platform=='win32':
        for f in ['msyh.ttc','simsun.ttc','Deng.ttf','arial.ttf']:
            try:return ImageFont.truetype(f,sz)
            except OSError:continue
    for f in ['/System/Library/Fonts/Supplemental/'+face,'/System/Library/Fonts/PingFang.ttc','/System/Library/Fonts/STHeiti Light.ttc']:
        try:return ImageFont.truetype(f,sz)
        except OSError:continue
    return ImageFont.load_default(size=sz)
def save(im):
    buf=io.BytesIO();im.save(buf,'JPEG',quality=93);return buf.getvalue()
for num,(code,title,series,flag,en,sky,sun,far,mid,near) in enumerate(catalog,1):
    random.seed(num)
    dst=S/code;dst.mkdir(exist_ok=True)
    W,H=840,1176
    img=Image.new('RGB',(W,H),sky);d=ImageDraw.Draw(img)
    def disc(x,y,r,c):d.ellipse((x-r,y-r,x+r,y+r),c)
    def line(x,y,a,b,c,w=2):d.line((x,y,a,b),c,w)
    def mountain(lev,amp,col,step=95):
        points=[]
        for x in range(-20,940,step):
            y=lev+random.randint(-amp,amp)
            if points:
                px,py=points[-1]
                for j in range(px+4,x,4):points.append((j,int(py+(y-py)*(j-px)/(x-px))+random.randint(-5,5)))
            points.append((x,y))
        d.polygon([(0,H)]+points+[(W,H)],col)
    def pine(x,y,h,c):
        line(x,y,x,y-h,c,max(1,int(.025*h)))
        for v in range(10,91,4):
            w=(.02+v*.0016)*h*random.uniform(.7,1.3);a=y-h+h*v*.01
            d.polygon([(x,a-.13*h),(x-w,a),(x+w,a)],c)
    def house(x,y,w,c):
        d.rectangle((x,y-w*.6,x+w,y),c)
        d.polygon([(x-8,y-w*.6),(x+w*.4,y-w),(x+w+7,y-w*.6)],near)
        d.rectangle((x+.15*w,y-.4*w,x+.33*w,y-.2*w),sun)
    fg='#fff0d1' if code in ('stars','moon') else near
    if code in ('stars','moon'):
        for _ in range(420):
            x=random.randrange(W);y=random.randrange(870)
            disc(x,y,random.choice([1,1,2,3]),random.choice([mid,far,fg]))
        for i in range(4):
            d.ellipse((82-55*i,447-i*65,747+55*i,890+44*i),outline=far,width=2)
        disc(420,615,142,sun);disc(462,573,131,sky)
        disc(149,540,13,fg);disc(740,694,21,fg)
        mountain(850,95,far);mountain(915,72,mid);mountain(945,84,near)
        for x in range(0,W,14):pine(x,1090,random.randint(60,160),near)
    elif code=='dune':
        disc(485,595,214,sun)
        for i,c in enumerate([far,mid,near]):
            pts=[(x,700+i*128+80*math.sin(x/178+i*1.7)) for x in range(0,860,4)]
            d.polygon(pts+[(W,H),(0,H)],c)
        line(0,829,840,829,near,13)
        for x in range(0,W,74):line(x,830,x,1180,near,10)
        for x in [72,212,352,492]:
            d.rounded_rectangle((x,765,x+137,822),9,near)
            for a in range(x+12,x+126,22):d.rectangle((a,779,a+13,799),sun)
        for x in [23,672,800]:
            line(x,830,x,674,near,6);line(x-20,698,x+20,698,near,6)
    elif code=='peak':
        disc(540,514,132,sun)
        mountain(662,145,far);mountain(758,120,mid)
        for i in range(-10,870,10):
            y=int(895+91*math.sin(i/185-1));pine(i,y,random.randint(40,210),near);line(i,y-8,i,H,near,14)
    else:
        disc(566,544,127,sun)
        mountain(672,65,far);mountain(728,52,mid)
        d.rectangle((0,742,W,H),far)
        for _ in range(480):
            x=random.randint(0,W);y=random.randint(746,H)
            line(x,y,x+random.randrange(5,72),y,sun if abs(x-550)<random.randrange(40,142) else random.choice([mid,sky]),random.randint(1,4))
        d.polygon([(0,703),(220,686),(394,759),(477,802),(0,890)],near)
        if code=='lake':
            for x in range(-10,246,12):pine(x,725,random.randint(90,240),near)
            house(214,726,115,mid)
        else:
            d.polygon([(140,705),(164,460),(206,460),(234,715)],'#fff3d8')
            for y in (517,609):d.rectangle((161-(y-517)*.09,y,211+(y-517)*.09,y+40),'#bb4839')
            d.rectangle((149,457,222,476),near);d.rectangle((164,414,207,457),near)
            d.rectangle((173,421,198,450),sun);d.polygon([(150,414),(185,379),(222,414)],near)
            house(221,715,78,mid)
        for x,y in [(637,380),(697,359),(598,403)]:
            d.line([(x-17,y-5),(x,y+4),(x+17,y-5)],near,4)
        d.polygon([(0,983),(95,920),(248,1002),(389,994),(548,1042),(840,917),(840,H),(0,H)],near)
    d.text((420,86),'I N K S H E L F     /     '+('%02d'%num),fill=fg,font=font(24,'Georgia.ttf'),anchor='mm')
    d.text((420,211),' '.join(title),fill=fg,font=font(96 if len(title)<5 else 80),anchor='mm',stroke_width=1)
    d.text((420,311),en,fill=fg,font=font(23,'Georgia.ttf'),anchor='mm')
    line(66,1080,775,1080,'#f1e4cc',2)
    d.text((66,1121),'墨 架  ·  试 读 本',fill='#f1e4cc',font=font(24),anchor='lm')
    d.text((775,1121),'VOL. 0'+str(num),fill='#f1e4cc',font=font(23,'Georgia.ttf'),anchor='rm')
    for name,blur in [('cover',False),('blur',True)]:
        (dst/(name+'.jpg')).write_bytes(preview(img,blur).getvalue())
    with zipfile.ZipFile(dst/'sample.cbz','w') as z:
        z.writestr('01.jpg',save(img))
        for idx,heading in enumerate(['十六级灰度','细线与留白','网点与层次'],1):
            chart=Image.new('L',(W,H),248);d=ImageDraw.Draw(chart)
            d.text((60,55),title+'   /   印刷校样   0'+str(idx),fill=50,font=font(28))
            d.text((60,165),heading,fill=20,font=font(64))
            for i in range(16):
                x,y=60+(i%4)*180,337+(i//4)*180
                if idx==1:d.rectangle((x,y,x+179,y+179),17*i)
                if idx==2:
                    for t in range(5,77,4+i):d.ellipse((x+90-t,y+90-t,x+90+t,y+90+t),outline=i*8,width=1+i//5)
                if idx==3:
                    for u in range(7,174,14):
                        for v in range(7,174,14):disc(x+u,y+v,1+i*.38,30)
            d.text((60,1092),'1264 × 1680     /     Kindle Paperwhite 6',fill=36,font=font(27,'Georgia.ttf'))
            z.writestr('0%d.jpg'%(idx+1),save(chart))
(S/'catalog.json').write_text(json.dumps([x[:4] for x in catalog],ensure_ascii=False))
