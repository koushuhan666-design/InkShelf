import vault,desktop
import hashlib,threading
render_lock=threading.Lock()
import refine
import io,zipfile,re,math,uuid,datetime,subprocess
from xml.sax.saxutils import escape
from pathlib import Path
from PIL import Image,ImageOps
import cv2 as cv,numpy as np,pymupdf as fitz
cv.setNumThreads(4)
W,H=1264,1680
tones={'A':1.13,'B':1.06,'C':1.0}
def image_entries(z):
    return [i for i in z.infolist() if not any(s.startswith(('.','__MACOSX')) for s in i.filename.split('/')) and re.search(r'\.(jpe?g|png|webp|bmp|gif|tiff?)$',i.filename,re.I)]
def source_count(path):
    if path.suffix=='.pdf':
        with vault.pdf(fitz,path) as doc:return len(doc)
    with vault.archive(path) as z:return len(image_entries(z))
def sources(path,offset=0):
    if path.suffix=='.pdf':
        with vault.pdf(fitz,path) as book:
            if book.needs_pass:raise ValueError('PDF 已加密，请提供解锁副本')
            for index in range(offset,len(book)):
                page=book[index]
                r=page.rect
                scale=min(2*W/r.width,2*H/r.height) if r.height/r.width<2 else 1.3*W/r.width
                scale=min(scale,math.sqrt(36000000/r.get_area()),30000/max(r.width,r.height))
                pix=page.get_pixmap(matrix=fitz.Matrix(scale,scale))
                yield Image.frombytes('RGB',(pix.width,pix.height),pix.samples)
        return
    with vault.archive(path) as z:
        files=image_entries(z)
        if sum(i.file_size for i in files)>12*1024**3:raise ValueError('解压后超过 12 GB')
        for f in sorted(files,key=lambda i:[int(s) if s.isdigit() else s.lower() for s in re.split(r'(\d+)',i.filename)])[offset:]:
            if f.file_size>256*1024**2:raise ValueError('单图文件过大')
            with z.open(f) as stream,Image.open(stream) as im:
                if im.width*im.height>60000000:raise ValueError('单图超过 6000 万像素')
                im=ImageOps.exif_transpose(im)
                if min(im.size)<16:raise ValueError('图片过小，无法安全分页')
                if im.has_transparency_data:
                    bg=Image.new('RGB',im.size,'white')
                    im=im.convert('RGBA');bg.paste(im,mask=im.getchannel('A'));im=bg
                yield im.convert('RGB')
def crop(a):
    h,w=a.shape
    def margin(rows):
        limit=int(len(rows)*.11)
        if not limit:return 0
        part=rows[:limit]
        hit=np.flatnonzero((part<241).sum(1)>=max(2,rows.shape[1]//1300))
        return max(0,(hit[0] if len(hit) else limit)-max(5,len(rows)//150))
    return a[margin(a):h-margin(a[::-1]),margin(a.T):w-margin(a.T[::-1])]
def seam(a):
    # Remove only narrow uniform gutters flanked by printed content.
    m=max(1,a.shape[1]//28)
    strip=a[:,:m]
    flat=(strip.std(0)<7)&((strip.mean(0)>235)|(strip.mean(0)<24))
    pos=np.flatnonzero(~flat)
    return a[:,pos[0]:] if len(pos) and pos[0] else a
def join(l,r,force,match_gray=True,report=None):
    if report is None:report={}
    if min(*l.shape,*r.shape)<16:return
    if not force and abs(l.shape[0]/r.shape[0]-1)>.09:return
    h=min(len(l),len(r),5000)
    def resize(a):return cv.resize(a,(round(a.shape[1]*h/len(a)),h),interpolation=cv.INTER_AREA)
    l=seam(resize(l)[:,::-1])[:,::-1];r=seam(resize(r))
    u=l[:,-5:].mean(1);v=r[:,:5].mean(1)
    n=max(2,h//48)
    def norm(a):return ((a-a.mean())/(a.std()+1)).astype('float32')
    scores=cv.matchTemplate(norm(v)[:,None],norm(u[n:-n])[:,None],cv.TM_CCOEFF_NORMED).ravel()
    d=int(scores.argmax())-n
    peak=float(scores.max())
    if not force:
        if not np.isfinite(peak) or peak<.61 or min(u.std(),v.std())<18:return
        report['review']='边缘线索不足'
        if peak<.88 or min(u.std(),v.std())<25:return
        if abs(d)>max(3,h//80):
            report['review']='上下错位较大'
            return
        # Require local agreement in several independent bands, not just one dark margin.
        left=u[n:-n]
        right=v[n+d:h-n+d]
        support=0
        for x,y in zip(np.array_split(left,5),np.array_split(right,5)):
            if min(x.std(),y.std())>15 and np.mean(norm(x)*norm(y))>.71:support+=1
        if support<3:
            report['review']='接缝只在局部吻合'
            return
        for edge in (u,v):
            changes=np.abs(np.diff(edge))>18
            if changes.sum()<10 or sum(section.any() for section in np.array_split(changes,6))<3:return
        # Repeating borders and ruled paper give multiple similarly likely offsets.
        peak=int(scores.argmax())
        far=np.abs(np.arange(len(scores))-peak)>max(3,h//240)
        if far.any() and scores[far].max()>scores[peak]-.04:
            report['review']='重复边框或网纹'
            return
        # A shared rectangular frame alone is a poor reason to join two unrelated pages.
        inner_l=l[:,max(0,l.shape[1]-18):-5].mean(1)
        inner_r=r[:,5:min(18,r.shape[1])].mean(1)
        if min(inner_l.std(),inner_r.std())<12 or np.mean(norm(inner_l[n:-n])*norm(inner_r[n+d:h-n+d]))<.38:
            report['review']='内侧画面不连贯'
            return
        report.pop('review',None)
    if not np.isfinite(scores.max()) or scores.max()<.72 or min(u.std(),v.std())<15:d=0
    if d:l=cv.copyMakeBorder(l,max(d,0),max(-d,0),0,0,0,value=255);r=cv.copyMakeBorder(r,max(-d,0),max(d,0),0,0,0,value=255)
    diff=float(np.clip(np.percentile(u,92)-np.percentile(v,92),-12,12))
    if not match_gray:diff=0
    r=cv.addWeighted(r,1,r,0,diff)
    report.update(seam=l.shape[1],shift=d)
    return np.hstack((l,r)),f'拼合 · 对齐 {d}px · 灰度 {diff:+.0f}'
def parts(a,strip):
    h,w=a.shape
    if min(h,w)<8:raise ValueError("页面过窄")
    if strip and h/w>H/W:
        step=max(1,int(w*H/W));start=0
        while h-start>step:
            end=start+step
            p=a[end-int(step*.22):end]
            ink=(p<238).mean(1)
            idx=np.flatnonzero(np.convolve(ink,np.ones(5)/5,'same')<.001)
            if len(idx):end=end-len(p)+idx[-1]
            yield a[start:end]
            start=end if len(idx) else end-int(.065*step)
        if start<h:yield a[start:]
    else:yield a
def fit(a,land):
    w,h=(H,W) if land else (W,H)
    y,x=a.shape;s=min(w/x,h/y)
    u=min(w,round(x*s*1.025));v=min(h,round(y*s*1.025))
    b=np.full((h,w),255,np.uint8)
    left=(w-u)//2;top=(h-v)//2
    b[top:top+v,left:left+u]=cv.resize(a,(u,v),interpolation=cv.INTER_AREA if s<1 else cv.INTER_LANCZOS4)
    return b
def adjust(a,edition=None):
    lo,mid,hi=np.percentile(a[::3,::3],[.4,50,99.4])
    black=min(22,lo*.65);white=max(233,255-(255-hi)*.68)
    gamma=np.clip(1+(mid-183)/1200,.91,1.055)
    base_contrast=1+max(0,205-(hi-lo))*.00045
    grain=cv.absdiff(a,cv.GaussianBlur(a,(5,5),.9))
    strength=float(np.clip(.34-grain.mean()/48,.07,.30))
    detail=a.astype('float32')-cv.GaussianBlur(a,(3,3),.72)
    sharp=np.clip(a+np.clip(detail,-15,15)*strength*(grain<32),0,255).astype('uint8')
    x=np.arange(256)
    curve=.78*np.clip((x-black)/(white-black),0,1)+.22*x/255
    # Give narrow ink strokes a little more coverage without thickening broad shadows.
    local=cv.GaussianBlur(sharp,(7,7),1.3)
    line=cv.subtract(local,sharp)
    ink=cv.subtract(sharp,cv.convertScaleAbs(line,alpha=.48))
    for key,g in tones.items():
        if edition and key!=edition:continue
        contrast=base_contrast+{'A':.33,'B':.23,'C':0.}[key]
        z=curve**(gamma*g)
        enhanced=z+(contrast-1)*4*z*(1-z)*(z-.5)
        # Blend back the original response in deep shadows.
        baseline=curve**gamma
        weight=1 if key=='C' else np.clip((baseline-.055)/.22,0,1)
        lut=np.maximum.accumulate(np.rint(255*np.clip(baseline+weight*(enhanced-baseline),0,1)).astype('uint8'))
        if key=='A':
            # Keep pale pencil work when raising paper contrast.
            tuned=cv.min(ink,cv.LUT(ink,lut))
        else:tuned=cv.LUT(sharp,lut)
        yield key,Image.fromarray(tuned),f'黑白场 {black:.0f}–{white:.0f} · γ {gamma*g:.2f} · 对比 {contrast:.2f} · 锐化 {strength:.2f}'
def pair_result(a,b,mode,pair,num,marks,edition,report=None):
    """Explicit joins reserve both pages. A marked single cannot be claimed from the left."""
    if mode=='strip' or marks.get(num) in ('single','split') or num+1 in marks:return
    force=marks.get(num)=='join'
    if not force:
        if pair=='off' or (pair=='cover' and num==1):return
        if a.shape[1]>=a.shape[0] or b.shape[1]>=b.shape[0]:return
    return join(*((b,a) if mode=='rtl' else (a,b)),force or pair!='auto',match_gray=edition!='C',report=report)

def arrange(a,paired,mode,layout,trim):
    strip=mode=='strip'
    wide=(paired or a.shape[1]>a.shape[0]*1.03) and not strip
    if trim:a=crop(a)
    if wide and layout=='split':
        pieces=list(np.array_split(a,2,1))
        if mode=='rtl':pieces.reverse()
    else:pieces=parts(a,strip)
    land=layout=='land' or (wide and layout=='auto')
    for piece in pieces:yield piece,land

def page_canvas(piece,land,fill):
    w,h=(H,W) if land else (W,H)
    if land and fill:
        # Exactly fill the Kindle landscape viewport without losing the outer panels.
        return cv.resize(piece,(w,h),interpolation=cv.INTER_AREA if piece.shape[1]>w else cv.INTER_CUBIC)
    if fill:return refine.canvas(piece,w,h,True)
    y,x=piece.shape
    s=min(w/x,h/y);u=max(1,round(x*s));v=max(1,round(y*s))
    result=np.full((h,w),255,np.uint8)
    left=(w-u)//2;top=(h-v)//2
    result[top:top+v,left:left+u]=cv.resize(piece,(u,v),interpolation=cv.INTER_AREA if s<1 else cv.INTER_CUBIC)
    return result

def groups(images,mode,pair,marks,edition,offset=0):
    """Visit non-overlapping page groups in exactly the same order for scan and export."""
    it=enumerate(images,offset+1);pending=None
    while True:
        item=pending or next(it,None);pending=None
        if not item:break
        report={};num,im=item;through=num; a=np.asarray(im.convert('L'));note=f'原稿 {num}'
        strip=mode=='strip'
        if not strip and ((pair!='off' and im.width<im.height) or marks.get(num)=='join'):
            pending=next(it,None)
            if pending:
                b=np.asarray(pending[1].convert('L'))
                result=pair_result(a,b,mode,pair,num,marks,edition,report)
                if result is not None:
                    report['inputs']=(a,b)
                    through=pending[0];a,desc=result;note+=f'–{pending[0]} · '+desc
                    l,r=(pending[1],im) if mode=='rtl' else (im,pending[1])
                    im=Image.new('RGB',(l.width+r.width,max(l.height,r.height)),'white')
                    im.paste(l);im.paste(r,(l.width,0));pending=None
        yield num,through,im,a,note,report

def clear_ink(frame):
    """Lift shaded paper and midtones without raising solid ink or clipping highlights."""
    hist=cv.calcHist([frame],[0],None,[256],[0,256]).reshape(-1)
    # Ignore pure ink and white margins when estimating shadow density.
    grey=hist[18:238].sum()
    shadow=hist[18:115].sum()/max(1.,grey)
    # Limit correction on almost-black scenes and pages with very few greys.
    weight=min(1.,grey/(frame.size*.045))*min(1.,hist[140:].sum()/(frame.size*.15))
    gamma=1.-weight*(.13+.12*shadow)
    x=np.arange(256,dtype=np.float64)
    t=np.clip((x-12.)/243.,0.,1.)
    fade=np.clip((x-12.)/33.,0.,1.)
    lift=243.*(t**gamma-t)*fade
    lut=np.maximum.accumulate(np.rint(x+lift)).clip(0,255).astype('uint8')
    return cv.LUT(frame,lut)

def finish_tone(output,edition,style='bright'):
    """The reader uses the same final ink curves as EPUB, without Kindle margins."""
    if edition=='E':
        # Compensate for pale artwork without flattening near-black detail or staining white paper.
        x=[0,16,40,65,85,100,120,140,160,180,200,220,235,245,252,255]
        y=[0,5,10,15,21,27,37,50,68,92,123,161,200,230,248,255]
        lut=np.rint(np.interp(np.arange(256),x,y)).astype('uint8')
        deep=cv.LUT(output,lut)
        if min(deep.shape)>2:
            # Boost the dark side of fine strokes, taper at black and leave flats alone.
            local=cv.GaussianBlur(deep,(7,7),1.28)
            residual=cv.subtract(local,deep).astype(np.float32)
            taper=np.minimum(1.,deep.astype(np.float32)/78)
            gain=np.clip((residual-3)*.94,0,42)*taper
            deep=cv.subtract(deep,np.rint(gain).astype(np.uint8))
        return deep,'深墨 · 淡线补强'
    if edition=='A':
        from ink_tone import adaptive_ink
        output,weight=adaptive_ink(output)
        return output,('黑 · 自适应加深强度 '+str(round(weight*100))+'%' if weight>.005 else '黑 · 保留原有明暗')
    if edition=='D':return clear_ink(output),'清透 · 提亮暗部'
    if edition=='B' and style=='bright':
        from bright import high_contrast
        return high_contrast(output),'透亮高对比'
    return output,'标准'

def ink_proof(gray):
    # Same 16 reflectance steps as the workbench preview, including its paper and ink limits.
    steps=(np.asarray(gray,dtype=np.int32)+8)//17
    return 43+(174*steps+7)//15

def suggest_tone(images):
    """Rank print curves on representative pages, using a 16-step soft proof only for scoring."""
    import v4
    samples=[]
    for image in images:
        gray=image.convert('L')
        # Project oversized sources to the output panel before measuring fine lines.
        if gray.height>gray.width*2.4:gray.thumbnail((W,3*H))
        else:gray.thumbnail((H,W) if gray.width>gray.height else (W,H))
        w,h=gray.size
        a=np.asarray(gray.crop((w//20,h//20,w-w//20,h-h//20)))
        if min(a.shape)<3:continue
        hist=np.bincount(a.ravel(),minlength=256)/a.size
        cdf=hist.cumsum()
        # Ignore borders, specks and nearly uniform sheets without ignoring sparse text.
        lo,hi=map(int,np.searchsorted(cdf,[.006,.965]))
        if hi-lo<34:continue
        mass=hist[:min(226,hi-15)]
        if mass.sum()<.008:continue
        floor=int(np.searchsorted(mass.cumsum(),mass.sum()*.075))
        # A repeated dark peak is more useful than the very darkest pixel of a scan.
        peak=int(np.argmax(np.convolve(hist[:64],[1,2,1],'same')))
        if hist[max(0,peak-3):peak+4].sum()>.015:floor=min(floor,peak)
        # Oscillating ridges are prone to merging into dark flats on a small screen.
        b=a.astype(np.int16)
        ripple=np.maximum(np.minimum(b[1:-1,1:-1]-b[1:-1,:-2],b[1:-1,1:-1]-b[1:-1,2:]),
                          np.minimum(b[1:-1,1:-1]-b[:-2,1:-1],b[1:-1,1:-1]-b[2:,1:-1]))
        texture=float((ripple>17).mean())
        # Mid-grey ink on light paper can coexist with solid black lettering. Track
        # line pixels separately so that black borders do not hide a faint drawing.
        near=cv.dilate(a,cv.getStructuringElement(cv.MORPH_CROSS,(5,5)))
        strokes=(near>215)&(a<=near.astype(np.int16)-25)
        line=np.bincount(a[strokes],minlength=256)/a.size
        faint=float(line[82:216].sum()/max(line.sum(),.012))
        # Collect local light/dark pairs at two distances and both orientations.
        counts=np.zeros(65536,dtype=np.int64)
        for plane in (b,b.T):
            for gap in (1,3):
                x,y=plane[:,gap:],plane[:,:-gap]
                contrast=np.abs(x-y)
                mask=(contrast>=9)&(contrast<=95)
                code=np.minimum(x,y)[mask].astype(np.int32)*256+np.maximum(x,y)[mask]
                counts+=np.bincount(code,minlength=65536)
        ids=np.flatnonzero(counts)
        weights=counts[ids]/max(1,counts.sum())
        axis=np.arange(256,dtype=np.uint8).reshape(1,-1)
        bases={'C':axis.ravel(),'E':finish_tone(axis,'E')[0].ravel()}
        # Evaluate the edge-sensitive curve on the sampled image. For each grey
        # value, retain the mean post-filter response, without keeping any pages.
        if faint>.53 and hi>=225 and texture<.10:
            deep=finish_tone(a,'E')[0]
            levels=np.bincount(a.ravel(),weights=deep.ravel(),minlength=256)
            used=hist>0
            bases['E'][used]=np.rint(levels[used]/(a.size*hist[used])).astype(np.uint8)
        for ed in ('A','B','D'):
            lut=v4.line_tones(axis)[2 if ed=='A' else 1]
            if ed in ('A','D'):
                # The adaptive curve depends on page content, so evaluate on the page.
                frame=cv.LUT(a,lut)
                output,_=finish_tone(frame,ed)
                bases[ed]=axis.ravel().copy()
                bases[ed][a]=output
            else:bases[ed]=finish_tone(lut,ed)[0].ravel()
        samples.append((floor,hi,cdf[112],texture,hist,ids//256,ids%256,weights,bases,line,faint))
    n=len(samples)
    if not n:return dict(edition='C',tuning=[0]*4,reason='有效层次不足，保留原始灰度',count=0)
    floor,white,density,texture=np.median([p[:4] for p in samples],axis=0)
    # Only lift a likely paper background. A night scene need not contain white.
    paper=min(32,round((248-white)*.74)) if 187<=white<240 and density<.32 else 0
    pale_lines=np.median([p[-1] for p in samples])
    votes=max(1,math.ceil(n*.2))
    if n>=2 and sum(p[2]>.35 for p in samples)>=votes and sum(p[0]>=65 and p[2]<.18 for p in samples)>=votes:
        reason='深浅差异大，温和调整。可按章节分批制作'
        candidates=[('C',[3,3,5,4]),('C',[0,0,0,0]),('C',[0,0,5,0])]
    elif texture>.075:
        reason='细密纹理多，保护网点层次'
        candidates=[('C',[0,0,7,-8]),('C',[0,0,4,-3]),('C',[0,0,0,0]),('D',[0,0,2,-6])]
    elif density>.32 or white<182:
        reason='暗部占比高，保留黑位并拉开暗灰'
        candidates=[('C',[0,0,19,-6]),('D',[0,0,7,-5]),('C',[0,0,11,-3]),('C',[0,0,6,0])]
    elif floor>=50 and pale_lines>.70 and white>=234 and density<.16 and np.median([p[-2].sum() for p in samples])>.025:
        reason='墨线普遍偏浅，补强浅灰并保留暗部'
        candidates=[('E',[0,0,0,0]),('E',[0,0,12,-3]),('E',[0,0,-8,0]),('A',[10,0,-14,0]),('C',[12,0,-24,0])]
    elif floor>=50 and white>=200:
        reason='线条偏淡，适度加深'+('并清理灰底' if paper else '')
        black=min(42,round((floor-28)*.43))
        candidates=[('A',[black//2,paper,1,5]),('A',[0,paper,5,0]),('C',[black,paper,-8,12]),('C',[black//2,paper,-4,7])]
    elif pale_lines>.53 and white>=227 and density<.22:
        reason='浅灰线条较多，压低中间调，保护纸白'
        candidates=[('C',[8,0,-22,1]),('C',[5,0,-14,0]),('A',[0,0,-9,0]),('C',[0,0,-7,0])]
    elif paper:
        reason='纸底偏灰，提白并保留浅灰'
        candidates=[('C',[0,paper,5,4]),('C',[3,max(1,paper//2),3,4]),('D',[0,max(1,paper//3),0,-4])]
    elif floor<8 and density<.25 and np.median([s[4][16:240].sum() for s in samples])<.035:
        reason='黑白线稿，保持清晰边界'
        candidates=[('B',[0,0,0,0]),('C',[0,0,0,0])]
    else:
        reason='灰阶丰富，兼顾线条和浅灰'
        candidates=[('C',[3,3,5,4]),('C',[0,0,0,0]),('C',[0,0,6,-4]),('B',[0,0,4,-8])]
    pale_book=any(ed=='E' for ed,_ in candidates)
    def score(option):
        ed,values=option
        curve=np.asarray(tone_lut(values))
        costs=[]
        for ink,bg,dark,grain,hist,x,y,weights,bases,line,faint in samples:
            out=curve[bases[ed]]
            screen=ink_proof(out)
            # Measure the relative contrast remaining between neighbouring shades.
            left,right=screen[x],screen[y]
            visible=(right-left)/(right+left)
            required=np.minimum(.16,(y-x)/(x+y+86))
            loss=np.maximum(0,required-visible)/required
            merged=np.sum(weights*loss*(1.+(x<65)+(y>202)))
            clipped=hist[12:244] @ ((screen[12:244]==43)|(screen[12:244]==217))
            shift=hist @ np.abs(out-np.arange(256))/255
            cost=3*merged+4*clipped+.38*shift
            if dark>.32 or bg<182:
                cost+=abs(screen[65]-ink_proof(82))/44
            elif ink>=50 and bg>=200 and grain<=.075:
                cost+=abs(screen[ink]-ink_proof(max(19,ink*(.30 if faint>.70 else .55))))/48
            if faint>.53 and bg>=227 and dark<.22 and grain<=.075:
                # Strengthen soft strokes, avoiding global black clipping.
                strokes=np.arange(82,216)
                if ink>=50 and faint>.70 and grain<=.075:
                    # Aim for distinct dark strokes and several steps of grey above them.
                    target=ink_proof(np.interp(strokes,[82,126,170,215],[22,40,88,156]))
                else:target=ink_proof(np.maximum(20,strokes-28))
                cost+=np.sum(line[82:216]*np.abs(screen[82:216]-target))/max(.01,line[82:216].sum())/20
            if 187<=bg<240 and dark<.32:cost+=abs(screen[bg]-ink_proof(246))/44
            if pale_book and faint>.70 and bg>=229 and dark<.20 and grain<.075:
                # Washed-out scans need sufficient ink on the simulated paper. Protect
                # against a solution that preserves weak contrasts but stays too pale.
                original=hist @ (217-ink_proof(np.arange(256)))/174
                coverage=hist @ (217-screen)/174
                target=min(.39,original*1.90)
                cost+=14*max(0,target-coverage)+6*max(0,coverage-target-.035)
            costs.append(cost)
        return .72*np.mean(costs)+.28*np.percentile(costs,90)
    ed,values=min(candidates,key=score)
    return dict(edition=ed,tuning=values,reason=reason,count=n)


def tone_lut(tuning):
    """Same monotone transfer as the interactive workbench, before JPEG encoding."""
    black,paper,mid,contrast=tuning
    values=[]
    for i in range(256):
        x=min(1,max(0,(i-black)/(255-black-paper)))
        x+=mid/55*x*(1-x)
        x+=contrast/55*x*(1-x)*(2*x-1)
        values.append(int(255*x+.5))
    return values

def render(path,out,mode,pair,layout,trim,log,quality=95,clean=False,fill=False,style="classic",edition="B",images=None,marks=None,trial=None,reuse=None,stored=None,first=1,sideways=False,tuning=None,model='anime',strategy=None):
    marks=marks or {}
    pages=[]
    offset=trial['offset'] if trial is not None else 0
    if images is None:images=sources(path,offset)
    for num,through,im,a,note,report in groups(images,mode,pair,marks,edition,offset):
        if trial is not None:
            im.thumbnail((1800,3200))
            im.save(out/'before.jpg',quality=94)
        reused=0
        enhanced=False
        if model in ('cugan','fast','balanced') and clean:
            import cugan,enrich,sr_store
            stamp=sr_store.signature(path)
            layers=[]
            for j in range(num,through+1):
                n=first+j-1
                layer=stored(n) if stored else None
                if layer is None:
                    bank=getattr(reuse,'layers',None)
                    key=(model,stamp,n)
                    cached_layer=bank.get(key) if bank is not None else None
                    if cached_layer is None:
                        data=cugan.upscale(path,n) if model=='cugan' else enrich.upscale(path,stamp,n,model,sr_store.root.parent/'.scratch')
                        if not data:raise cugan.ModelError('页面过大，无法使用所选超分算法。请关闭超分或先缩小原稿。')
                        layer=cv.imdecode(np.frombuffer(data,np.uint8),cv.IMREAD_GRAYSCALE)
                        if bank is not None and trial is not None:
                            bank[key]=(layer,np.empty(0))
                            while sum(x.nbytes+y.nbytes for x,y in bank.values())>80*1024**2:del bank[next(iter(bank))]
                    else:layer=cached_layer[0]
                else:reused+=1
                layers.append(layer)
            if through==num:a=layers[0]
            else:
                joined=join(*(layers[::-1] if mode=='rtl' else layers),True,match_gray=edition!='C',report=report)
                if joined is None:raise cugan.ModelError('拼合失败，请核对拼页标记。')
                a=joined[0]
            note+=' · '+{'cugan':'Real-CUGAN SE 2× 降噪 3','fast':'OpenComic 2× 快速','balanced':'OpenComic 2× 均衡'}[model]
            if reused:note+=f' · 复用超分 {reused} 页'
            enhanced=True
        elif stored is not None and clean and model=='anime' and style=='bright':
            # Use the original scan for the pairing decision. Rebuild that pair at the enhanced resolution.
            layers=[stored(first+j-1) for j in range(num,through+1)]
            reused=sum(x is not None for x in layers)
            if reused:
                import v4
                if through!=num:
                    for j,layer in enumerate(layers):
                        if layer is None:
                            with render_lock:
                                original=report['inputs'][j]
                                layers[j]=v4.stages(original,'periodic',W,H,log,neutral=True)
                    ordered=layers[::-1] if mode=='rtl' else layers
                    joined=join(*ordered,True,match_gray=edition!='C',report=report)
                    if joined is None:reused=0
                    else:a=joined[0]
                else:a=layers[0]
                if reused:note+=f' · 复用超分 {reused} 页'
        wide=through==num and a.shape[1]>a.shape[0]*1.03 and mode!='strip'
        if marks.get(num)=='split':
            if not wide:raise ValueError('Only landscape pages can be split')
            note+=' · 手动对半拆页'
        pieces=arrange(a,through!=num,mode,'split' if marks.get(num)=='split' else layout,trim)
        if trial is not None:
            pieces=list(pieces)
            pick=trial['piece']
            pick=len(pieces)-1 if pick<0 else min(pick,len(pieces)-1)
            trial.update(piece=pick,count=len(pieces),through=through,wide=wide)
            if through!=num:
                view=crop(a) if trim else a
                margin=(view.ctypes.data-a.ctypes.data)%a.strides[0]
                ratio=(report['seam']-margin)/view.shape[1]
                if not fill:
                    scale=min(H/view.shape[1],W/view.shape[0])
                    ratio=.5+(ratio-.5)*round(view.shape[1]*scale)/H
                trial['seam']=max(0,min(1,ratio))
            pieces=[pieces[pick]]
        for piece,land in pieces:
            w,h=(H,W) if land else (W,H)
            frame=page_canvas(piece,land,fill)
            i=len(pages)+1
            info=dict(src=num,spread=through!=num or (wide and land),note=note+(' · 横屏' if land else ' · 竖屏'),size=frame.shape[::-1])
            turn=bool(sideways and info['spread'] and land)
            if turn:
                info.update(size=(W,H),turned=True)
                info['note']+=' · 横持阅读'
            if trial is not None:trial.update(turned=turn,spread=info['spread'])
            if reused and (i==1 or pages[-1]['src']!=num):info['reused']=reused
            # Only complete, matching master JPEGs are reused. No source paths or titles in cache keys.
            cache_key=None
            if reuse is not None:
                cache_key=(hashlib.sha256(piece.tobytes()).digest(),piece.shape,land,fill,quality,edition,style,clean,reused,turn,model,tuple(tuning or (0,0,0,0)))
                cached=reuse.get(cache_key)
                if cached is not None:
                    raw,params=cached
                    (out/f'{edition}{i}.jpg').write_bytes(raw)
                    info[edition]=params
                    info['note']+=' · 复用预览'
                    if trial is not None:trial['hit']=True
                    pages.append(info)
                    continue
            if edition=='C' and (not clean or model=='off'):
                info['note']+=' · 原图灰度'
                variants=[('C',Image.fromarray(frame),'仅排版缩放 · 无去纹、超分或调色')]
            elif clean and style=='bright':
                import v4
                master=piece
                if model=='off':
                    info['note']+=' · 不超分'
                elif model=='anime' and not reused:
                    info['note']+=' · Anime4K ×2'
                    layers=getattr(reuse,'layers',None)
                    k=(cache_key[:2],'anime-master') if layers is not None else None
                    if layers is not None and k in layers:
                        master=layers[k][0]
                    else:
                        with render_lock:master=v4.stages(piece,'periodic',w,h,log,neutral=True)
                        if layers is not None and trial is not None:
                            layers[k]=(master,np.empty(0))
                            while sum(x.nbytes+y.nbytes for x,y in layers.values())>80*1024**2:
                                del layers[next(iter(layers))]
                if edition=='C':
                    output,label=page_canvas(master,land,fill),'原始灰度'
                else:
                    chosen=master if edition=='E' else v4.line_tones(master)[2 if edition=='A' else 1]
                    output,label=finish_tone(page_canvas(chosen,land,fill),edition,style)
                info['note']+=' · '+label
                variants=[(edition,Image.fromarray(output),label)]
            elif clean and style in ('periodic','lines','natural','strong'):
                import v4
                desc='V4 斜纹抑制' if style=='periodic' else 'V4 保线去纹' if style=='lines' else 'V4 自然保纹' if style=='natural' else 'V4 强去纹'
                if reused or enhanced:
                    info['note']+=' · '+desc
                    chosen=v4.line_tones(piece)[2 if edition=='A' else 1]
                else:
                    info['note']+=' · '+desc+' · Anime4K ×2'
                    # Network output depends on input pixels and filter only, not the print edition.
                    layers=getattr(reuse,'layers',None)
                    stage=style
                    k=(cache_key[:2],stage) if layers is not None else None
                    if layers is not None and k in layers:
                        normal,bold=layers[k]
                    else:
                        with render_lock:_,normal,bold=v4.stages(piece,stage,w,h,log)
                        if layers is not None and trial is not None:
                            layers[k]=(normal,bold)
                            while sum(a.nbytes+b.nbytes for a,b in layers.values())>80*1024**2:
                                del layers[next(iter(layers))]
                    chosen=bold if edition=='A' else normal
                output=page_canvas(chosen,land,fill)
                output,label=finish_tone(output,edition,style)
                variants=[(edition,Image.fromarray(output),label)]
            elif clean:
                up,plain,deep=refine.super_stages(piece,w,h)
                if i==1:log(f'Anime4K VL ×2 · 输入 {piece.shape[1]} × {piece.shape[0]} · 后处理 {up.shape[1]} × {up.shape[0]}')
                info['note']+=' · Anime4K VL ×2'
                variants=((k,Image.fromarray(refine.canvas(a,w,h,fill)),desc) for k,a,desc in [
                    ('C',up,'神经网络超分'),('B',plain,'去网纹'),('A',deep,'去网纹 + 线条加深')] if k==edition)
            else:variants=adjust(frame,edition)
            if fill:info['note']+=' · 满屏优先'
            for key,img,params in variants:
                if tuning and any(tuning):
                    img=img.convert('L').point(tone_lut(tuning))
                    params+=' · 灰阶微调'
                if turn:img=img.transpose(Image.Transpose.ROTATE_270)
                img.save(out/f'{key}{i}.jpg',quality=quality,subsampling=0,optimize=True,dpi=(300,300))
                info[key]=params
                if trial is not None and cache_key is not None:
                    reuse[cache_key]=((out/f'{key}{i}.jpg').read_bytes(),params)
                    while len(reuse)>40 or sum(len(item[0]) for item in reuse.values())>48*1024**2:
                        reuse.pop(next(iter(reuse)))
            pages.append(info)
            log(f'已制作 {i} 页 · '+info['note'])
        if trial is not None:break
        log(f"已处理原稿 {through} · 已制作 {len(pages)} 页")
    if not pages:raise ValueError('没有可读页面')
    return pages
def publish(out,pages,key,title,rtl,with_pdf=False,display_title=None):
    name=escape(display_title or title);direction='rtl' if rtl else 'ltr'
    if with_pdf:pdf=fitz.open();pdf.set_metadata({'title':title+'-PDF','author':'InkShelf'})
    manifest=spine=nav=''
    chapter_nav=any('chapter' in p for p in pages)
    if key=='X':
        # Include a dedicated title page, never reusing the first comparison.
        from PIL import ImageDraw,ImageFont
        card=Image.new('L',(W,H),250)
        draw=ImageDraw.Draw(card)
        def heading(y,text,size):
            font=desktop.font(size)
            draw.text((W//2,y),text,fill=12,font=font,anchor='mm')
        heading(280,'INKSHELF    /    PW 6',43)
        v4name=pages[0].get('v4name')
        heading(530,v4name or 'Anime4K  ×2' if len(pages)==4 else '漫画试读',126)
        heading(700,f'独立封面  ·  正文 {len(pages)} 页',49)
        labels=['01     旧版加深','02     超分去网纹','03     超分去网纹 + 加深','04     超分去网纹 + 浓墨'] if len(pages)==4 else ['01   原调','02   浓墨']
        if v4name=='透亮高对比':labels=['01     上一版 Anime4K','02     V4 原调','03     透亮高对比','04     V4 浓墨']
        elif v4name:labels=['01     上一版 Anime4K','02     V4 原调','03     V4 标准','04     V4 浓墨']
        if len(pages)==3:labels=['01   旧版保线  /  Anime4K','02   默认斜纹抑制  /  Anime4K','03   斜纹抑制  /  OpenComic V3']
        for i,label in enumerate(labels):heading(935+112*i,label,47)
        card.save(out/'title.jpg',quality=94,optimize=True)
        pages=[dict(size=(W,H),asset='title.jpg')]+pages
    with zipfile.ZipFile(out/(title+'.epub'),'w') as z:
        z.writestr('mimetype','application/epub+zip')
        z.writestr('META-INF/container.xml','''<container xmlns="urn:oasis:names:tc:opendocument:xmlns:container" version="1.0"><rootfiles><rootfile full-path="book.opf" media-type="application/oebps-package+xml"/></rootfiles></container>''')
        for i,p in enumerate(pages,1):
            w,h=p['size'];src=out/p.get('asset',f'{key}{i}.jpg')
            if with_pdf:page=pdf.new_page(width=w*.24,height=h*.24);page.insert_image(page.rect,filename=str(src))
            ext=p['ext'] if key=='R' else 'jpg'
            mime={'jpg':'jpeg','png':'png','gif':'gif'}[ext]
            z.write(src,f'{i}.{ext}')
            cover=' properties="cover-image"' if i==1 and key in ('X','R') else ''
            if i==1 and key not in ('X','R'):
                with Image.open(src) as im:
                    im.thumbnail((600,800));buf=io.BytesIO();im.save(buf,'JPEG',quality=88)
                z.writestr('cover.jpg',buf.getvalue())
                manifest+='<item id="cover" href="cover.jpg" media-type="image/jpeg" properties="cover-image"/>'
            manifest+=f'<item id="i{i}" href="{i}.{ext}" media-type="image/{mime}"{cover}/><item id="p{i}" href="{i}.xhtml" media-type="application/xhtml+xml"/>'
            mark=('id="ink-'+('turned' if p.get('turned') else 'wide')+'-'+str(i)+'" ') if p.get('spread') else ''
            spine+=f'<itemref {mark}idref="p{i}" properties="rendition:page-spread-center"/>'
            caption=('封面' if i==1 else labels[i-2]) if key=='X' else str(i)
            if 'chapter' in p:caption=escape(p['chapter'])
            if 'chapter' in p or i==1 or not chapter_nav:nav+=f'<li><a href="{i}.xhtml">{caption}</a></li>'
            marker=f'<span style="position:absolute;left:562px;top:382px;width:140px;text-align:center;background:white;color:black;font:bold 26px/32px sans-serif">{i-1} / 3</span>' if key=='X' and len(pages)==4 and i>1 else ''
            z.writestr(f'{i}.xhtml',f'''<html xmlns="http://www.w3.org/1999/xhtml" xml:lang="zh"><head><title>{i}</title><meta name="viewport" content="width={w}, height={h}"/></head><body style="margin:0;padding:0"><div><img style="display:block" width="{w}" height="{h}" src="{i}.{ext}" alt="第 {i} 页"/>{marker}</div></body></html>''')
        z.writestr('nav.xhtml',f'''<html xmlns="http://www.w3.org/1999/xhtml" xmlns:epub="http://www.idpf.org/2007/ops" xml:lang="zh"><head><title>目录</title></head><body><nav epub:type="toc"><h1>{name}</h1><ol>{nav}</ol></nav></body></html>''')
        now=datetime.datetime.now(datetime.timezone.utc).strftime('%Y-%m-%dT%H:%M:%SZ')
        z.writestr('book.opf',f'''<package xmlns="http://www.idpf.org/2007/opf" version="3.0" unique-identifier="uid" xml:lang="zh"><metadata xmlns:dc="http://purl.org/dc/elements/1.1/"><dc:identifier id="uid">urn:uuid:{uuid.uuid4()}</dc:identifier><dc:title>{name}</dc:title><dc:language>zh</dc:language><dc:creator>InkShelf</dc:creator><meta property="dcterms:modified">{now}</meta><meta property="rendition:layout">pre-paginated</meta><meta property="rendition:orientation">auto</meta><meta property="rendition:spread">none</meta></metadata><manifest><item id="nav" properties="nav" href="nav.xhtml" media-type="application/xhtml+xml"/>{manifest}</manifest><spine page-progression-direction="{direction}">{spine}</spine></package>''')
    if not with_pdf:return
    if rtl:pdf.xref_set_key(pdf.pdf_catalog(),'ViewerPreferences','<</Direction/R2L>>')
    path=out/(title+'-PDF.pdf')
    pdf.save(path,deflate=True);pdf.close()
    with vault.pdf(fitz,path) as doc:
        assert len(doc)==len(pages)
        for p,meta in zip(doc,pages):
            pix=p.get_pixmap(dpi=300,colorspace=fitz.csGRAY)
            assert (pix.width,pix.height)==tuple(meta['size'])
def validate(path):
    import jdk4py,epubcheck
    jar=Path(epubcheck.__file__).parent/'epubcheck.jar'
    java=str(jdk4py.JAVA_HOME/('bin/java.exe' if desktop.WINDOWS else 'bin/java'))
    if desktop.WINDOWS:
        # Windows java.exe can replace non-ANSI argument characters with '?'.
        # Keep the original untouched. Launch from a private directory using
        # Unicode CreateProcessW and only ASCII arguments for the checker.
        import os, shutil, tempfile
        with tempfile.TemporaryDirectory(prefix='ink-check-') as tmp:
            stage=Path(tmp)
            target=stage/'book.epub'
            try:os.link(path,target)
            except OSError:shutil.copyfile(path,target)
            check=str(jar)
            if not check.isascii():
                try:check=os.path.relpath(jar,stage)
                except ValueError:pass
                if not check.isascii():
                    shutil.copytree(jar.parent,stage/'checker')
                    check='checker/epubcheck.jar'
            r=desktop.command([java,'-jar',check,target.name],cwd=stage,capture_output=True,text=True,timeout=600)
    else:
        r=desktop.command([java,'-jar',str(jar),str(path)],capture_output=True,text=True,timeout=600)
    if r.returncode:raise ValueError((r.stderr+r.stdout)[:700])
    return r.stdout[-220:]
