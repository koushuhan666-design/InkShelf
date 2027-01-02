'use strict';
const rd=$('reader'),pan=$('spread'),papers=$('papers');
let volume=null,story=null,sourceBook=null,at=1,readingStamp=0,fullScreen=false,pageGroup=0,navRev=0,activeChapter=0,changing=false;
let prefs={},offset=0,saveTimer,scrollFrame,liveMethod='off',sheetObserver,visible=new Set(),srRun=0;
const defaults=()=>({direction:'auto',layout:'single',fit:'contain',stretchY:100,paper:'night',magnify:100,light:100});
const methodNames={rtl:'从右向左',ltr:'从左向右',scroll:'上下滚动',vertical:'上下翻页'};
const method=()=>prefs.direction==='auto'?(volume?.detected||'ltr'):prefs.direction;
const scrolling=()=>method()==='scroll',vertical=()=>method()==='vertical',dual=()=>!scrolling()&&!vertical()&&prefs.layout==='double',rtl=()=>method()==='rtl';
const toolbar=(open)=>{closePopups();rd.classList.toggle('focus',!open);pan.focus({preventScroll:true})};
function closePopups(){
 for(let id of ['chapters','pages','preferences'])$(id).hidden=true;
 for(let id of ['directory','choosePage','settings'])$(id).classList.remove('on');
 $('previews').replaceChildren()
}
function panel(id,button){
 const show=$(id).hidden;toolbar(true);
 if(show){$(id).hidden=false;$(button).classList.add('on')}
 return show
}
function physicalPage(n){return +n+(volume.base||0)}
function url(n){return 'leaf/'+volume.id+'/'+physicalPage(n)}
function saveRead(closed=false){
 clearTimeout(saveTimer);if(!volume)return;
 readingStamp=Math.max(Date.now(),readingStamp+1);
 return api('position/'+volume.id,{page:physicalPage(at),frac:scrolling()?offset:0,settings:prefs,closed,stamp:readingStamp}).catch(()=>{if(rd.open&&!closed)notify('阅读进度保存失败')})
}
function scheduleSave(){clearTimeout(saveTimer);saveTimer=setTimeout(()=>saveRead(),210)}
function leafBounds(n){
 if(!volume.made&&!volume.clipped){
  const e=episodes().find(x=>(!story||x.variants.some(v=>v.id===sourceBook?.id))&&x.start<=n&&n<=x.end);
  if(e)return e
 }
 return {start:1,end:volume.pages}
}
function spreadPage(n){return volume.spreads?.includes(physicalPage(n))}
function spreadStart(n){
 const first=leafBounds(n).start;
 if(!dual()||n===first||spreadPage(n))return n;
 let begin=first+1;
 for(const physical of volume.spreads||[]){
  const p=physical-(volume.base||0);
  if(p>=begin&&p<n)begin=p+1
 }
 return n-(n-begin)%2
}
function pagesAt(n){
 if(!dual())return [n];
 const {start,end}=leafBounds(n);
 return n>start&&n<end&&!spreadPage(n)&&!spreadPage(n+1)?[n,n+1]:[n]
}
function episodes(){
 if(story)return story.episodes;
 return (volume.toc||[]).map((t,index)=>({label:t.title,start:t.page,end:volume.toc[index+1]?.page-1||volume.pages,index}))
}
function syncPageBar(){
 if(!volume)return;
 const list=episodes(),idx=volume.episodeIndex??list.findIndex(e=>(!story||e.variants.some(b=>b.id===sourceBook?.id))&&e.start<=at&&at<=e.end);
 activeChapter=Math.max(0,idx);
 const ep=list[activeChapter],several=list.length>1;
 $('chapterLabel').textContent=ep&&several?'›　'+numberLabel(activeChapter)+'　'+ep.label:'';
 $('meter').textContent=(several?'第 '+(activeChapter+1)+' 话　':'')+at+' / '+volume.pages;
 $('lastChapter').hidden=$('nextChapter').hidden=$('directory').hidden=!several;
 $('lastChapter').disabled=!activeChapter;
 $('nextChapter').disabled=activeChapter>=list.length-1;
 const range=pagesAt(at);
 $('nextCTA').hidden=scrolling()||!several||$('nextChapter').disabled||range.at(-1)<(volume.made||volume.clipped?volume.pages:ep.end);
 $('prevLeaf').disabled=at===1&&!activeChapter;
 $('nextLeaf').disabled=range.at(-1)===volume.pages&&$('nextChapter').disabled;
 if(document.activeElement!==$('at'))$('at').value=at;
 if(document.activeElement!==$('slider'))$('slider').value=at;
 $('total').textContent=(range.length>1?'– '+range[1]+' ':'')+'/ '+volume.pages;
}
async function auth(b){
 if(!b.private)return;
 const rev=detailNonce,r=await api('unlock/'+b.id,{});
 if(rev!==detailNonce||mode!=='nsfw'){await api('lock',{[b.id]:r.token});throw Error('已切换书架')}
 tokens[b.id]=r.token
}
async function readBook(b,output='',start=0,w=null){
 if(changing)return;changing=true;conceal();draw();const rev=detailNonce;
 try{
  await auth(b);
  const v=await api(link('read/'+b.id,b.id),{output});
  if(!output){clipSource(v,w,b,start||v.page);if(v.clipped)start=v.page}
  v.output=!!output;if(output)v.editionFile=b.exports?.find(f=>f.name===output);if(rev===detailNonce)startReading(v,b,output?null:w,start)
 }finally{changing=false}
}
let readerVersion='made';
function canRead(w,e){
 return !!e&&(sourceReady(e.b)||(readerVersion==='made'&&e.made))
}
function clipSource(v,w,b,start){
 if(!w?.removed?.length)return;
 const e=w.episodes.find(e=>e.variants.some(x=>x.id===b.id)&&start>=e.start&&start<=e.end);
 if(!e)throw Error('此章已从目录移除，请先恢复。');
 v.clipped=true;v.base=e.start-1;v.episodeIndex=e.index;v.pages=e.end-e.start+1;
 v.page=start-v.base
}
function mapPage(page,start,end,a,z){
 return a+Math.round(Math.min(end-start,Math.max(0,page-start))*(z-a)/Math.max(1,end-start))
}
async function readPreferred(w,e,force=false,relative=null){
 if(changing)return;
 const prev=volume;
 changing=true;
 if(!prev){conceal();draw()}
 const rev=detailNonce,valid=()=>rev===detailNonce&&volume===prev;
 try{
  if(prev)await saveRead();
  if(!valid())return;
  let v=null,owner=e.b,start=0;
  if(readerVersion==='made'&&e.made){
   try{
    const {choices}=w.demo?{choices:e.outputs.map(({owner,file})=>{
     const range=file.selection?.find(([id,a,z])=>id===e.b.id&&a===e.start&&z===e.end);
     return [{id:owner.id,filename:file.name,ranges:range?[range.slice(3,5)]:[]}]
    })}:await api('direct-options',{...chapterRequest([e]),reading:true});
    if(!valid())return;
    const item=choices[0]?.[0];
    if(item?.filename){
     const b=w.books.find(x=>x.id===item.id);
     await auth(b);if(!valid())return;
     const r=await api(link('read/'+b.id,b.id),{output:item.filename});
     const [first,last]=item.ranges[0]||[1,r.pages];
     if(first>=1&&last<=r.pages&&last>=first){
      const resume=r.stamp&&r.page>=first&&r.page<=last;
      owner=b;v={...r,made:true,editionFile:b.exports.find(f=>f.name===item.filename),episodeIndex:e.index,base:first-1,pages:last-first+1,page:resume?r.page-first+1:1};
      if(force)start=1;
      else if(!resume)start=e.b.read>=e.start&&e.b.read<=e.end?mapPage(e.b.read,e.start,e.end,1,v.pages):1
     }
    }
   }catch(err){if(!valid())return}
  }
  if(!valid())return;
  if(!v){
   const b=e.b;
   if(!loc(b)?.online)throw Error('原稿和成品都不可用，请检查存储位置。');
   await auth(b);if(!valid())return;
   v=await api(link('read/'+b.id,b.id),{});
   if(force||v.page<e.start||v.page>e.end)start=e.start
  }
  if(!valid())return;
  if(relative!==null)start=v.made?1+Math.round(relative*(v.pages-1)):e.start+Math.round(relative*(e.end-e.start));
  if(!v.made){clipSource(v,w,owner,start||v.page);if(v.clipped&&start)start=v.page}
  if(prev)await saveRead(true);
  if(valid())startReading(v,owner,w,start)
 }catch(err){if(valid())notify(err.message)}
 finally{changing=false}
}
async function openEpisode(index){
 if(!volume||changing)return;
 const ep=episodes()[index];if(!ep)return;
 toolbar(false);
 if(!ep.b){paint(ep.start);return}
 if((volume.made||volume.clipped)&&index===volume.episodeIndex){paint(1);return}
 if(!volume.made&&!volume.clipped&&ep.variants.some(b=>b.id===sourceBook?.id)&&
   (readerVersion==='original'||!story.books.some(b=>b.exports.length))){paint(ep.start);return}
 await readPreferred(story,ep,true)
}
$('readerVersion').onchange=async()=>{
 if(!volume||!story||changing)return;
 const el=$('readerVersion'),version=el.value,prev=volume,w=story,ep=episodes()[activeChapter];
 const rel=prev.made||prev.clipped?(at-1)/Math.max(1,prev.pages-1):(at-ep.start)/Math.max(1,ep.end-ep.start);
 el.disabled=true;
 try{
  await api('reader-version',{version});readerVersion=version;
  if(volume===prev)await readPreferred(w,ep,false,Math.min(1,Math.max(0,rel)))
 }catch(err){el.value=readerVersion;notify(err.message)}
 finally{el.disabled=false}
};

function jumpChapter(step){openEpisode(activeChapter+step)}
window.readLocal=async path=>{
 if(uploading||document.querySelector('dialog[open]:not(#reader)'))return notify('请先关闭当前对话框。');
 if(rd.open){const closed=new Promise(r=>rd.addEventListener('close',r,{once:true}));rd.close();await closed}
 conceal();draw();const stamp=detailNonce;
 try{const b=await api('local',{path});if(stamp===detailNonce)startReading(b)}catch(e){notify(e.message)}
};
$('direct').onclick=()=>native('direct');
function startReading(v,b=null,w=null,start=0){
 const swap=rd.open;
 srRun++;volume=v;story=w;sourceBook=b;
 $('versionLine').hidden=!w||!!w.demo;
 $('readerVersion').value=readerVersion;
 $('editionNote').textContent=!w||w.demo?'':v.made?'当前成品 · '+(v.editionFile?editionLabel(v.editionFile):'EPUB'):readerVersion==='made'?'本章没有可用成品，正在阅读原稿':'当前阅读原稿';
 if(!swap){
  liveMethod='off';$('readerTone').value='';$('srState').textContent='';
  prefs=defaults();
  for(const k of Object.keys(prefs))if(v.settings[k]!=null)prefs[k]=v.settings[k];
 }
 $('bookHeading').textContent=w?.name||v.title;$('readKind').textContent=v.kind;
 $('back').textContent=workId?'‹　作品详情':'‹　书架';
 $('slider').max=$('at').max=v.pages;
 applySettings();modal('reader');toolbar(false);paint(start||v.page,start?0:v.frac)
}
function resetSurface(){
 navRev++;sheetObserver?.disconnect();visible.clear();cancelAnimationFrame(scrollFrame);
 papers.replaceChildren();papers.className='';papers.removeAttribute('style');pan.scrollTop=pan.scrollLeft=0;
}
function paint(number,frac=0){
 if(!volume)return;
 at=Math.min(volume.pages,Math.max(1,Math.floor(number)||1));
 if(dual())at=spreadStart(at);
 offset=frac||0;
 if(scrolling()){
  if(!papers.classList.contains('long')||papers.dataset.book!==volume.id)buildStrip();
  scrollAt(at,offset);syncPageBar();scheduleSave();return
 }
 resetSurface();papers.style.flexDirection=rtl()?'row-reverse':'row';
 for(const n of pagesAt(at)){
  const im=node('img');papers.append(im);loadPage(im,n)
 }
 syncPageBar();scheduleSave()
}
function scrollAt(n,part=0){
 const el=papers.children[n-1];
 if(el)pan.scrollTop=el.offsetTop+el.offsetHeight*part
}
function fitScrollingSpread(im,box){
 const n=+im.dataset.page;
 if(!im.naturalWidth)return;
 const turn=spreadPage(n)&&volume.turned?.includes(physicalPage(n))&&pan.clientWidth>=pan.clientHeight;
 const ratio=im.naturalWidth/im.naturalHeight;
 box.style.aspectRatio=String((turn?1/ratio:ratio)*100/(prefs.stretchY||100));
 if(turn)Object.assign(im.style,{position:'absolute',left:'50%',top:'50%',width:(100*ratio)+'%',height:(100/ratio)+'%',transform:'translate(-50%,-50%) rotate(-90deg)'});
 else for(const k of ['position','left','top','width','height','transform'])im.style[k]=''
}
function fitPage(width,height,sourceRatio){
 const fit=prefs.fit;
 const fixed={'4:3':4/3,'3:2':3/2,'16:9':16/9}[fit];
 const ratio=fixed?(sourceRatio>=1?fixed:1/fixed):sourceRatio;
 const scale=prefs.magnify/100;
 const h=fit==='width'?width/ratio:fit==='height'?height:
  (fit==='cover'?Math.max:Math.min)(height,width/ratio);
 const stretch=fit==='stretch';
 return [(stretch?width:h*ratio)*scale,(stretch?height:h)*scale*(prefs.stretchY||100)/100]
}
function resizePages(){
 if(!volume)return;
 const W=pan.clientWidth,H=pan.clientHeight;
 if(!W||!H)return;
 if(scrolling()){
  const width=Math.min(W,prefs.fit==='width'||fullScreen?W:prefs.fit==='height'?H*.715:808)*prefs.magnify/100;
  papers.style.width=Math.round(width)+'px';
  for(const box of visible){const im=box.querySelector('img');if(im)fitScrollingSpread(im,box)}
  scrollAt(at,offset);return
 }
 const imgs=[...papers.querySelectorAll('img')];if(!imgs.length||imgs.some(i=>!i.naturalWidth))return;
 if(imgs.length===1&&spreadPage(at)){
  const im=imgs[0],storedSideways=volume.turned?.includes(physicalPage(at));
  const angle=storedSideways?(W>=H?-90:0):(W<H?90:0);
  const ratio=im.naturalWidth/im.naturalHeight;
  const [w,h]=fitPage(W,H,angle?1/ratio:ratio);
  papers.style.width=w+'px';papers.style.height=h+'px';
  papers.style.position='relative';papers.style.overflow='hidden';
  Object.assign(im.style,{position:'absolute',left:'50%',top:'50%',height:(angle?w:h)+'px',width:(angle?h:w)+'px',transform:'translate(-50%,-50%) rotate('+angle+'deg)'})
 }else{
  const sum=imgs.reduce((a,im)=>a+im.naturalWidth/im.naturalHeight,0);
  const [width,height]=fitPage(W-(imgs.length-1)*2,H,sum);
  for(const im of imgs){
   im.style.height=height+'px';
   im.style.width=width*(im.naturalWidth/im.naturalHeight)/sum+'px'
  }
 }
 pan.scrollLeft=Math.max(0,(pan.scrollWidth-W)/2);
 pan.scrollTop=prefs.fit==='cover'?Math.max(0,(pan.scrollHeight-H)/2):0
}
new ResizeObserver(resizePages).observe(pan);
function buildStrip(){
 resetSurface();papers.className='long';papers.dataset.book=volume.id;
 const frag=document.createDocumentFragment();
 const rev=navRev;
 sheetObserver=new IntersectionObserver(entries=>{
  if(rev!==navRev||!volume)return;
  for(const e of entries){
   const box=e.target;
   if(e.isIntersecting){
    visible.add(box);
    if(!box.children.length){let im=node('img');box.append(im);loadPage(im,+box.dataset.n)}
   }else if(visible.delete(box))box.replaceChildren()
  }
 },{root:pan,rootMargin:'850px 0px'});
 for(let n=1;n<=volume.pages;n++){
  const box=node('div','sheet');box.dataset.n=n;box.style.aspectRatio='5 / 7';frag.append(box);sheetObserver.observe(box)
 }
 const end=node('div','finish'),back=node('button','',workId?'返回作品详情':'返回书架');back.onclick=()=>rd.close();end.append(back);
 const list=episodes(),next=volume.made||volume.clipped?volume.episodeIndex+1:list.findIndex(e=>e.variants?.some(x=>x.id===sourceBook?.id)&&e.end===volume.pages)+1;
 if(story&&next&&next<list.length){
  let btn=node('button','','下一话　'+list[next].label+'　›');btn.onclick=()=>openEpisode(next);end.append(btn)
 }
 frag.append(end);papers.append(frag);resizePages()
}
pan.onscroll=()=>{
 if(!scrolling()||!volume)return;
 cancelAnimationFrame(scrollFrame);scrollFrame=requestAnimationFrame(()=>{
  if(!volume||!scrolling())return;
  const y=pan.scrollTop+Math.min(pan.clientHeight*.23,135);
  let lo=0,hi=volume.pages-1;
  while(lo<hi){const m=Math.ceil((lo+hi)/2);if(papers.children[m].offsetTop<=y)lo=m;else hi=m-1}
  if(pan.scrollTop+pan.clientHeight>=pan.scrollHeight-2)lo=volume.pages-1;
  at=lo+1;const cell=papers.children[lo];offset=Math.max(0,(pan.scrollTop-cell.offsetTop)/Math.max(1,cell.offsetHeight));
  syncPageBar();scheduleSave();queueSR()
 })
};
function loadPage(im,n){
 im.draggable=false;
 im.alt='第 '+n+' 页';im.dataset.page=n;im.style.visibility='hidden';im.decoding='async';
 im.onload=()=>{
  if(!im.isConnected||!volume)return;
  im.onload=null;im.style.visibility='visible';
  if(scrolling()){
   const box=im.parentElement,prior=box.offsetHeight;
   box.style.aspectRatio=im.naturalWidth+' / '+im.naturalHeight;fitScrollingSpread(im,box);
   if(n<at)pan.scrollTop+=box.offsetHeight-prior;
   else if(n===at&&offset>0)scrollAt(at,offset)
  }else{
   resizePages();pan.scrollLeft=Math.max(0,(pan.scrollWidth-pan.clientWidth)/2)
  }
  queueSR()
 };
 im.onerror=()=>{
  if(!im.isConnected)return;
  const btn=node('button','retry','第 '+n+' 页加载失败 · 重试');btn.onclick=()=>{const other=node('img');btn.replaceWith(other);loadPage(other,n)};im.replaceWith(btn)
 };
 im.src=url(n)+(liveMethod==='off'?'?stored=1'+toneQuery():'')
}
// Only the actively displayed region gets GPU work. Keep original pages visible until decoding succeeds.
let runningSR=false,srTimer;
function queueSR(){clearTimeout(srTimer);if(srLabels[liveMethod])srTimer=setTimeout(enhanceVisible,100)}
async function enhanceVisible(){
 if(runningSR||!volume||!srLabels[liveMethod])return;
 const list=scrolling()?[...visible].map(x=>x.querySelector('img')).filter(Boolean):[...papers.querySelectorAll('img')];
 const candidates=list.filter(im=>im.isConnected&&im.naturalWidth&&im.dataset.attempt!==liveMethod&&im.dataset.sr!==liveMethod)
   .filter(im=>{const r=im.getBoundingClientRect();return r.bottom>0&&r.top<pan.clientHeight+300})
   .sort((a,b)=>Math.abs(+a.dataset.page-at)-Math.abs(+b.dataset.page-at));
 if(!candidates.length)return;
 const im=candidates[0],method=liveMethod,job=srRun,n=im.dataset.page;
 runningSR=true;im.dataset.attempt=method;
 $('srState').textContent='第 '+n+' 页 · 去网纹、保线与超分中…';
 try{
  const response=await fetch('enhance/'+volume.id+'/'+physicalPage(n)+'/'+method+'?auto=1'+toneQuery());
  if(job!==srRun||!im.isConnected)return;
  if(response.status===204){$('srState').textContent='此页尺寸较大，保留原图';return}
  if(!response.ok)throw Error();
  const uri=URL.createObjectURL(await response.blob());
  try{
   const img=new Image();img.draggable=false;img.src=uri;await img.decode();
   if(job!==srRun||!im.isConnected)return;
   img.dataset.page=n;img.dataset.sr=method;img.alt=im.alt;img.style.cssText=im.style.cssText;
   im.replaceWith(img);$('srState').textContent='第 '+n+' 页 · '+({hit:'复用已保存超分',memory:'仅本次使用，保存失败',saved:'已超分并保存'}[response.headers.get('X-Ink-Cache')]||'已增强')+' · '+img.naturalWidth+' × '+img.naturalHeight
  }finally{URL.revokeObjectURL(uri)}
 }catch{if(job===srRun)$('srState').textContent=window.chrome?.webview&&method!=='anime'?'显卡超分不可用，已保留原图。可切换至 Anime4K。':'超分不可用，已保留原图'}
 finally{runningSR=false;queueSR()}
}
function movePage(step){
 if(!volume)return;
 const n=step===1?at+pagesAt(at).length:at-1;
 if(n>volume.pages||n<1){jumpChapter(step);return}
 paint(n)
}
function applySettings(){
 for(const [k,v] of Object.entries(prefs))$(k).value=v;
 $('magnify').value=prefs.magnify;$('zoomVal').textContent=prefs.magnify+'%';$('lightVal').textContent=prefs.light+'%';
 rd.dataset.paper=prefs.paper;$('slider').dir=!scrolling()&&rtl()?'rtl':'ltr';
 $('layout').parentElement.hidden=scrolling()||vertical();
 $('direction').options[0].textContent='自动 · '+methodNames[volume.detected||'ltr'];
 const recipe=volume.editionFile?.recipe?.options;
 const model=recipe?modelName(recipeModel(recipe)):'';
 const origin=volume.made||volume.output?['成品 EPUB',model].filter(Boolean).join(' · '):story?'原稿 '+volume.kind:volume.kind;
 $('readKind').textContent=origin+'  ·  '+methodNames[method()];
 $('stretchValue').textContent=prefs.stretchY+'%';
 for(const opt of $('fit').options)opt.hidden=scrolling()&&!['contain','width','height'].includes(opt.value);
 $('fit').value=scrolling()&&!['contain','width','height'].includes(prefs.fit)?'contain':prefs.fit;
 $('styleNote').textContent=(story?'这部作品':'这本书')+'会记住阅读方式和布局';
 $('track').classList.toggle('reverseTrack',rtl());
 $('prevLeaf').textContent=vertical()?'↑':rtl()?'›':'‹';
 $('nextLeaf').textContent=vertical()?'↓':rtl()?'‹':'›';
 $('enhancement').value=liveMethod;$('readerToneLabel').hidden=liveMethod==='raw';
 rd.style.setProperty('--brightness',prefs.light+'%')
}
function showPages(n){
 if(!volume)return;
 pageGroup=Math.floor((n-1)/12)*12+1;
 const end=Math.min(volume.pages,pageGroup+11);
 $('previews').replaceChildren();$('earlier').disabled=pageGroup<=1;$('later').disabled=end>=volume.pages;
 $('block').textContent=pageGroup+' – '+end+' / '+volume.pages;
 for(let i=pageGroup;i<=end;i++){
  const btn=node('button',pagesAt(at).includes(i)?'on':''),im=node('img');
  im.alt='';im.src=url(i)+'?thumb=1';im.loading='lazy';
  btn.ariaLabel='跳至第 '+i+' 页';btn.append(im,node('span','',i));
  btn.onclick=()=>{toolbar(false);paint(i)};$('previews').append(btn)
 }
}
$('directory').onclick=()=>{
 if(!panel('chapters','directory'))return;
 const list=episodes();$('tocTitle').textContent='全部章节　'+list.length;
 $('readList').replaceChildren(...list.map((e,i)=>{
  let b=node('button',i===activeChapter?'on':'',numberLabel(i)+'　'+e.label);
  b.onclick=()=>openEpisode(i);return b
 }));$('readList').querySelector('.on')?.scrollIntoView({block:'nearest'})
};
$('earlier').onclick=()=>showPages(pageGroup-12);$('later').onclick=()=>showPages(pageGroup+12);
$('choosePage').onclick=()=>{if(panel('pages','choosePage'))showPages(at)};
$('settings').onclick=()=>panel('preferences','settings');
$('doneChapters').onclick=$('donePrefs').onclick=$('donePages').onclick=closePopups;
$('mini').onclick=()=>toolbar(true);$('hideBar').onclick=()=>toolbar(false);$('meter').onclick=()=>$('choosePage').click();
$('lastChapter').onclick=()=>jumpChapter(-1);$('nextCTA').onclick=$('nextChapter').onclick=()=>jumpChapter(1);
for(const option of $('srTone').options)$('readerTone').append(option.cloneNode(true));
function toneQuery(){return $('readerTone').value?'&tone='+$('readerTone').value:''}
$('readerTone').onchange=$('enhancement').onchange=()=>{
 $('readerToneLabel').hidden=$('enhancement').value==='raw';
 liveMethod=$('enhancement').value;srRun++;$('srState').textContent=srLabels[liveMethod]?'准备增强…':'';
 resetSurface();paint(at,offset)
};
$('stretchY').addEventListener('pointerdown',e=>e.currentTarget.focus({preventScroll:true}));
for(const id of ['magnify','light','direction','layout','fit','paper','stretchY']){
 $(id).oninput=e=>{
  const val=e.target.value;
  prefs[id]=['magnify','light','stretchY'].includes(id)?Number(val):val;
  applySettings();
  if(['direction','layout'].includes(id))paint(at);
  else{if(id==='fit'||id==='magnify'||id==='stretchY')resizePages();scheduleSave()}
 }
}
$('restore').onclick=()=>{prefs=defaults();liveMethod='off';$('readerTone').value='';srRun++;$('srState').textContent='';applySettings();resetSurface();paint(at)};
$('prevLeaf').onclick=()=>movePage(-1);$('nextLeaf').onclick=()=>movePage(1);
$('jump').onsubmit=e=>{e.preventDefault();let n=+$('at').value;toolbar(false);paint(n)};
$('slider').oninput=e=>$('at').value=e.target.value;
$('slider').onchange=e=>{let n=+e.target.value;pan.focus({preventScroll:true});closePopups();paint(n)};
// Keep native image selection off the page surface, without intercepting scrolling.
function pageSurface(e){return !e.target.closest('button,input,select,a')}
for(const event of ['selectstart','dragstart'])pan.addEventListener(event,e=>{
 if(pageSurface(e))e.preventDefault()
});
pan.addEventListener('mousedown',e=>{
 if(e.button!==0||!pageSurface(e))return;
 e.preventDefault();
 const selection=window.getSelection();
 if(selection&&pan.contains(selection.anchorNode))selection.removeAllRanges();
 pan.focus({preventScroll:true})
});
pan.onclick=e=>{
 if(e.target.closest('button'))return;
 if(!rd.classList.contains('focus'))return toolbar(false);
 const x=e.clientX/window.innerWidth,y=e.clientY/window.innerHeight;
 if(vertical()){if(y<.28||y>.72)movePage(y>.72?1:-1);else toolbar(true);return}
 if(!scrolling()&&(x<.27||x>.73))movePage((x<.27)===rtl()?1:-1);
 else toolbar(true)
};
window.screenChanged=on=>{
 fullScreen=on;rd.classList.toggle('comicScreen',on);
 $('fullScreen').textContent=on?'退出全屏':'漫画全屏';
 if(on&&!rd.open){native('fullscreen','off');return}
 if(on)toolbar(false);
 requestAnimationFrame(resizePages)
};
$('fullScreen').onclick=()=>{native('fullscreen',fullScreen?'off':'on');toolbar(false)};
$('back').onclick=()=>rd.close();
rd.oncancel=e=>{
 if(!$('pages').hidden||!$('preferences').hidden||!$('chapters').hidden){e.preventDefault();closePopups()}
 else if(fullScreen){e.preventDefault();native('fullscreen','off')}
 else if(!rd.classList.contains('focus')){e.preventDefault();toolbar(false)}
};
rd.onclose=async()=>{
 const done=saveRead(true);
 volume=story=sourceBook=null;srRun++;resetSurface();$('bookHeading').textContent=$('chapterLabel').textContent=$('readList').textContent='';closePopups();
 if(fullScreen)native('fullscreen','off');
 conceal();draw();await done;await refresh();
 if(directJob&&$('directBox').open)await loadDirect()
};
document.addEventListener('keydown',e=>{
 if($('srBox').open||!rd.open||!volume||['INPUT','SELECT'].includes(e.target.tagName)||e.metaKey||e.altKey||e.ctrlKey)return;
 const upDown=step=>{
  if(scrolling()||pan.scrollHeight>pan.clientHeight+1)pan.scrollBy({top:step*pan.clientHeight*.78,behavior:'smooth'});
  else movePage(step)
 };
 const handler={ArrowUp:()=>upDown(-1),ArrowDown:()=>upDown(1),ArrowLeft:()=>movePage(!scrolling()&&rtl()?1:-1),ArrowRight:()=>movePage(!scrolling()&&rtl()?-1:1),
    PageUp:()=>upDown(-1),PageDown:()=>upDown(1),Home:()=>paint(1),End:()=>paint(volume.pages),
    f:()=>$('fullScreen').click(),F:()=>$('fullScreen').click(),' ':()=>scrolling()?pan.scrollBy({top:pan.clientHeight*.87,behavior:'smooth'}):movePage(1)}[e.key];
 if(handler){e.preventDefault();handler()}
});

// A trackpad gesture (including momentum) advances just one page.
let wheelAt=0,wheelSum=0,wheelDone=false;
pan.addEventListener('wheel',e=>{
 if(!volume||scrolling()||e.ctrlKey||e.metaKey||pan.scrollWidth>pan.clientWidth+2||pan.scrollHeight>pan.clientHeight+2)return;
 const horizontal=Math.abs(e.deltaX)>Math.abs(e.deltaY);
 if(vertical()&&horizontal)return;
 const delta=horizontal?e.deltaX*(rtl()?-1:1):e.deltaY;
 if(!delta)return;
 e.preventDefault();
 const now=performance.now();
 if(now-wheelAt>160){wheelDone=false;wheelSum=0}
 wheelAt=now;
 if(wheelDone)return;
 wheelSum+=delta*(e.deltaMode?32:1);
 if(Math.abs(wheelSum)>=35){wheelDone=true;movePage(Math.sign(wheelSum))}
},{passive:false});

// Use the same preflight for a selection on the shelf and a page range in the reader.
let srStopping=null,srDialog=null,srCheck=0,srTask=null,srTimerId,startingSR=false;
const toneLabels={A:'黑',B:'透亮',D:'清透',E:'深墨',color:'保留原色'};
function defaultTone(){
 const value=workflow.srTone&&workflow.srTone!=='follow'?workflow.srTone:workflow.edition||'A';
 return toneLabels[value]?value:'color'
}
const srLabels={cugan:'Real-CUGAN SE 2× 降噪 3',anime:'Anime4K',fast:'OpenComic 快速',balanced:'OpenComic 均衡'};
async function prepareSR(w,list){
 if(srTask?.active)return showSRTask();
 if(!list.length)return;
 const request={...chapterRequest(list),tokens:{}},stamp=rev;
 const job={request,heading:w.name,scope:list.length+' 章 · 原稿',reader:false};
 beginSR(job);
 try{
  for(const b of new Set(list.map(e=>e.b))){
   if(srDialog!==job||stamp!==rev)return;
   if(b.private){await auth(b);request.tokens[b.id]=tokens[b.id]}
  }
  if(srDialog!==job||stamp!==rev)return;
  job.ready=true;await planSR()
 }catch(e){if(srDialog===job)$('srSummary').textContent=e.message}
}
function beginSR(job){
 srDialog=job;
 $('srSpace').textContent='';$('srTitle').textContent=job.heading;
 $('srTarget').textContent=job.scope;
 $('srModel').value=job.reader&&srLabels[liveMethod]?liveMethod:workflow.sr||'anime';
 $('srTone').value=(job.reader&&liveMethod!=='raw'&&$('readerTone').value)||defaultTone();
 $('srTone').disabled=!job.ready;
 $('srModel').disabled=!job.ready;
 $('srSummary').textContent='正在检查页面和本机空间…';
 $('srSave').disabled=true;$('srSave').textContent='开始超分';
 $('srDescription').textContent=job.output?'仅用于这份成品的阅读。重新制作会从原稿取图。':'阅读时显示所选画面。制作 EPUB 时可复用相同算法的底图，按画面预设调色。';
 modal('srBox')
}
async function planSR(){
 const job=srDialog;if(!job?.ready||startingSR)return;
 const seq=++srCheck,method=$('srModel').value;
 $('srModel').disabled=$('srTone').disabled=false;$('srSave').disabled=true;job.approved=null;
 $('srSummary').textContent='正在检查已保存页面…';
 try{
  const d={...job.request,method,tone:$('srTone').value},p=await api('sr-plan',d);
  if(srDialog!==job||seq!==srCheck)return;
  job.approved={...d,proof:p.proof};
  const more=p.total-p.hits;
  $('srSummary').textContent='共 '+p.total+' 页 · 已保存 '+p.hits+' 页 · 还需处理 '+more+' 页';
  $('srSpace').textContent='本机可用 '+size(p.free)+' · 剩余空间低于 2 GB 时停止';
  $('srSave').textContent=more?'开始超分（'+more+' 页）':'使用已保存版本';
  $('srSave').disabled=false
 }catch(e){if(srDialog===job&&seq===srCheck)$('srSummary').textContent=e.message}
}
$('srTone').onchange=$('srModel').onchange=planSR;
$('srBox').onclose=()=>{srDialog=null;srCheck++;for(const id of ['srTitle','srTarget','srSummary','srSpace'])$(id).textContent=''};
$('srBox').oncancel=e=>{if(startingSR)e.preventDefault()};
$('srSave').onclick=async()=>{
 const job=srDialog;if(!job?.approved||startingSR)return;
 startingSR=true;
 const controls=$('srBox').querySelectorAll('button,select');controls.forEach(b=>b.disabled=true);
 try{
  const state=await api('sr-start',job.approved);
  if(srDialog===job){
   if(job.reader&&volume?.id===job.request.session){
    liveMethod='off';$('readerTone').value='';srRun++;$('srState').textContent='';applySettings();resetSurface();paint(at,offset)
   }
   $('srBox').close()
  }
  showSRTask(state);pollSR()
 }catch(e){if(srDialog===job)$('srSummary').textContent=e.message}
 finally{startingSR=false;controls.forEach(b=>b.disabled=false)}
};
$('srPicked').onclick=()=>{const w=activeWork();if(w)prepareSR(w,selectedChapters(w))};
$('srReader').onclick=()=>{
 if(!volume||srDialog)return;
 if(srTask?.active)return showSRTask();
 const ep=episodes()[activeChapter];
 const first=volume.made?physicalPage(1):ep?.start||1,last=volume.made?physicalPage(volume.pages):ep?.end||volume.pages;
 beginSR({ready:true,reader:true,output:!!volume.output||!!volume.made,request:{session:volume.id,first,last},heading:story?.name||volume.title,
 scope:(ep?ep.label+' · ':'')+(volume.made||volume.output?'成品':'原稿')+' · P'+first+'–'+last});
 planSR()
};
function showSRTask(state=srTask){
 if(!state?.job)return;
 srTask=state;
 const {active,done,total,hits,large,failed,reason,stopped}=state;
 let message=active?'提前超分中':reason||failed||large?'超分部分完成':stopped?'已停止超分':'超分已完成';
 message+=' · '+srLabels[state.method]+' · '+toneLabels[state.tone]+' · '+done+'/'+total+' 页';
 if(hits)message+=' · 复用 '+hits+' 页';
 if(large)message+=' · 超大页跳过 '+large;
 if(failed)message+=' · 失败 '+failed;
 if(reason)message+=' · '+reason;
 if(!active&&done<total)message+=' · 重新选择相同范围即可续做';
 for(const id of ['srBar','srReadBar']){
  const box=$(id);box.hidden=false;
  box.querySelector('span').textContent=message;
  const meter=box.querySelector('progress');meter.max=total;meter.value=done;
  const btn=box.querySelector('button');
  btn.textContent=active?(srStopping===state.job?'正在停止…':'停止'):'收起';btn.disabled=active&&srStopping===state.job;
  btn.onclick=async()=>{
   if(!active){$('srBar').hidden=$('srReadBar').hidden=true;return}
   srStopping=state.job;btn.disabled=true;btn.textContent='正在停止…';try{await api('sr-stop',{job:state.job})}catch(e){srStopping=null;notify(e.message)}
  }
 }
 $('srReader').disabled=active;
 const work=activeWork();
 if(active||!work)$('srPicked').disabled=true;
 if(!active&&work&&!volume)drawDetail(work);
 if(!active&&volume&&liveMethod==='off'&&!changing){resetSurface();paint(at,offset)}
}
async function pollSR(){
 clearTimeout(srTimerId);
 try{
  const state=await api('sr-progress');
  if(state.job===srTask?.job)showSRTask(state)
 }catch{}
 if(srTask?.active)srTimerId=setTimeout(pollSR,1300)
}
$('srClear').onclick=async()=>{
 if(!confirm('清理本机 上所有书架和本地文件的超分缓存？原稿、成品和阅读进度会保留。'))return;
 await api('sr-clear',{});if(activeWork())drawDetail(activeWork());$('srBar').hidden=$('srReadBar').hidden=true;await locations()
};

// WebKit may reload the shelf while the local processor is still running.
window.addEventListener('DOMContentLoaded',async()=>{
 try{const state=await api('sr-progress');if(state.active&&!srTask){showSRTask(state);pollSR()}}catch{}
});
