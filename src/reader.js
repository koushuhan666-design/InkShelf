'use strict';
const rd=$('reader'),pan=$('spread'),papers=$('papers');
let volume=null,story=null,sourceBook=null,at=1,readingStamp=0,fullScreen=false,pageGroup=0,navRev=0,activeChapter=0,changing=false;
let prefs={},offset=0,saveTimer,scrollFrame,liveMethod='off',sheetObserver,visible=new Set(),srRun=0;
const defaults=()=>({direction:'auto',layout:'single',fit:'contain',paper:'night',magnify:100,light:100});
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
function url(n){return 'leaf/'+volume.id+'/'+n}
function saveRead(closed=false){
 clearTimeout(saveTimer);if(!volume)return;
 readingStamp=Math.max(Date.now(),readingStamp+1);
 return api('position/'+volume.id,{page:at,frac:scrolling()?offset:0,settings:prefs,closed,stamp:readingStamp}).catch(()=>{if(rd.open&&!closed)notify('阅读进度保存失败')})
}
function scheduleSave(){clearTimeout(saveTimer);saveTimer=setTimeout(()=>saveRead(),210)}
function pagesAt(n){return dual()&&n>1&&n<volume.pages?[n,n+1]:[n]}
function episodes(){
 if(story)return story.episodes;
 return (volume.toc||[]).map((t,index)=>({label:t.title,start:t.page,end:volume.toc[index+1]?.page-1||volume.pages,index}))
}
function syncPageBar(){
 if(!volume)return;
 const list=episodes(),idx=list.findIndex(e=>(!story||e.variants.some(b=>b.id===sourceBook?.id))&&e.start<=at&&at<=e.end);
 activeChapter=Math.max(0,idx);
 const ep=list[activeChapter],several=list.length>1;
 $('chapterLabel').textContent=ep&&several?'›　'+numberLabel(activeChapter)+'　'+ep.label:'';
 $('meter').textContent=(several?'第 '+(activeChapter+1)+' 话　':'')+at+' / '+volume.pages;
 $('lastChapter').hidden=$('nextChapter').hidden=$('directory').hidden=!several;
 $('lastChapter').disabled=!activeChapter;
 $('nextChapter').disabled=activeChapter>=list.length-1;
 const range=pagesAt(at);
 $('nextCTA').hidden=scrolling()||!several||$('nextChapter').disabled||range.at(-1)<ep.end;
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
  if(rev===detailNonce)startReading(v,b,output?null:w,start)
 }finally{changing=false}
}
async function openEpisode(index){
 if(!volume||changing)return;
 const ep=episodes()[index];if(!ep)return;
 toolbar(false);
 if(!ep.b||ep.variants.some(b=>b.id===sourceBook?.id)){paint(ep.start);return}
 const b=ep.b;
 if(!loc(b)?.online)return notify('该话存储位置离线。');
 changing=true;const prev=volume,rev=detailNonce;
 try{
  await auth(b);
  const v=await api(link('read/'+b.id,b.id),{});
  if(volume!==prev||rev!==detailNonce)return;
  await saveRead(true);
  if(volume!==prev||rev!==detailNonce)return;
  startReading(v,b,story,ep.start)
 }finally{changing=false}
}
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
 volume=v;story=w;sourceBook=b;
 if(!swap){
  liveMethod='off';$('srState').textContent='';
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
 if(dual()&&at>1&&at%2)at--;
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
function resizePages(){
 if(!volume)return;
 const W=pan.clientWidth,H=pan.clientHeight;
 if(scrolling()){
  const width=Math.min(W,prefs.fit==='width'?W:prefs.fit==='height'?H*.715:808)*prefs.magnify/100;
  papers.style.width=Math.round(width)+'px';scrollAt(at,offset);return
 }
 const imgs=[...papers.querySelectorAll('img')];if(!imgs.length||imgs.some(i=>!i.naturalWidth))return;
 const w=imgs.reduce((a,im)=>a+im.naturalWidth/im.naturalHeight,0);
 const h=(prefs.fit==='width'?(W-2)/w:prefs.fit==='height'?H:Math.min(H,(W-2)/w))*prefs.magnify/100;
 for(const im of imgs){im.style.height=Math.max(1,Math.floor(h))+'px';im.style.width='auto'}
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
 const list=episodes(),next=list.findIndex(e=>e.variants?.some(x=>x.id===sourceBook?.id)&&e.end===volume.pages)+1;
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
 im.alt='第 '+n+' 页';im.dataset.page=n;im.style.visibility='hidden';im.decoding='async';
 im.onload=()=>{
  if(!im.isConnected||!volume)return;
  im.onload=null;im.style.visibility='visible';
  if(scrolling()){
   const box=im.parentElement,prior=box.offsetHeight;
   box.style.aspectRatio=im.naturalWidth+' / '+im.naturalHeight;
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
 im.src=url(n)
}
// Only the actively displayed region gets GPU work. Keep original pages visible until decoding succeeds.
let runningSR=false,srTimer;
function queueSR(){clearTimeout(srTimer);if(liveMethod!=='off')srTimer=setTimeout(enhanceVisible,100)}
async function enhanceVisible(){
 if(runningSR||!volume||liveMethod==='off')return;
 const list=scrolling()?[...visible].map(x=>x.querySelector('img')).filter(Boolean):[...papers.querySelectorAll('img')];
 const candidates=list.filter(im=>im.isConnected&&im.naturalWidth&&im.dataset.attempt!==liveMethod&&im.dataset.sr!==liveMethod)
   .filter(im=>{const r=im.getBoundingClientRect();return r.bottom>0&&r.top<pan.clientHeight+300})
   .sort((a,b)=>Math.abs(+a.dataset.page-at)-Math.abs(+b.dataset.page-at));
 if(!candidates.length)return;
 const im=candidates[0],method=liveMethod,job=srRun,n=im.dataset.page;
 runningSR=true;im.dataset.attempt=method;
 $('srState').textContent='第 '+n+' 页处理中…';
 try{
  const response=await fetch('enhance/'+volume.id+'/'+n+'/'+method);
  if(job!==srRun||!im.isConnected)return;
  if(response.status===204){$('srState').textContent='此页尺寸较大，保留原图';return}
  if(!response.ok)throw Error();
  const uri=URL.createObjectURL(await response.blob());
  try{
   const img=new Image();img.src=uri;await img.decode();
   if(job!==srRun||!im.isConnected)return;
   img.dataset.page=n;img.dataset.sr=method;img.alt=im.alt;img.style.cssText=im.style.cssText;
   im.replaceWith(img);$('srState').textContent='第 '+n+' 页 · 已增强至 '+img.naturalWidth+' × '+img.naturalHeight
  }finally{URL.revokeObjectURL(uri)}
 }catch{if(job===srRun)$('srState').textContent='超分不可用，已保留原图'}
 finally{runningSR=false;queueSR()}
}
function movePage(step){
 if(!volume)return;
 const n=step===1?at+pagesAt(at).length:at-(dual()&&at>2?2:1);
 if(n>volume.pages||n<1){jumpChapter(step);return}
 paint(n)
}
function applySettings(){
 for(const [k,v] of Object.entries(prefs))$(k).value=v;
 $('magnify').value=prefs.magnify;$('zoomVal').textContent=prefs.magnify+'%';$('lightVal').textContent=prefs.light+'%';
 rd.dataset.paper=prefs.paper;$('slider').dir=!scrolling()&&rtl()?'rtl':'ltr';
 $('layout').parentElement.hidden=scrolling()||vertical();
 $('direction').options[0].textContent='自动 · '+methodNames[volume.detected||'ltr'];
 $('readKind').textContent=volume.kind+'  ·  '+methodNames[method()];
 $('styleNote').textContent=(story?'这部作品':'这本书')+'会记住阅读方式和布局';
 $('track').classList.toggle('reverseTrack',rtl());
 $('prevLeaf').textContent=vertical()?'↑':rtl()?'›':'‹';
 $('nextLeaf').textContent=vertical()?'↓':rtl()?'‹':'›';
 $('enhancement').value=liveMethod;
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
$('enhancement').onchange=()=>{
 liveMethod=$('enhancement').value;srRun++;$('srState').textContent=liveMethod==='off'?'':'准备增强…';
 resetSurface();paint(at,offset)
};
for(const id of ['magnify','light','direction','layout','fit','paper']){
 $(id).oninput=e=>{
  const val=e.target.value;
  prefs[id]=['magnify','light'].includes(id)?Number(val):val;
  applySettings();
  if(['direction','layout'].includes(id))paint(at);
  else{if(id==='fit'||id==='magnify')resizePages();scheduleSave()}
 }
}
$('restore').onclick=()=>{prefs=defaults();liveMethod='off';srRun++;$('srState').textContent='';applySettings();resetSurface();paint(at)};
$('prevLeaf').onclick=()=>movePage(-1);$('nextLeaf').onclick=()=>movePage(1);
$('jump').onsubmit=e=>{e.preventDefault();let n=+$('at').value;toolbar(false);paint(n)};
$('slider').oninput=e=>$('at').value=e.target.value;
$('slider').onchange=e=>{let n=+e.target.value;pan.focus({preventScroll:true});closePopups();paint(n)};
pan.onclick=e=>{
 if(e.target.closest('button'))return;
 if(!rd.classList.contains('focus'))return toolbar(false);
 const x=e.clientX/window.innerWidth,y=e.clientY/window.innerHeight;
 if(vertical()){if(y<.28||y>.72)movePage(y>.72?1:-1);else toolbar(true);return}
 if(!scrolling()&&(x<.27||x>.73))movePage((x<.27)===rtl()?1:-1);
 else toolbar(true)
};
window.screenChanged=on=>{fullScreen=on;$('fullScreen').textContent=on?'退出全屏':'全屏';resizePages()};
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
 conceal();draw();await done;await refresh()
};
document.addEventListener('keydown',e=>{
 if(!rd.open||!volume||['INPUT','SELECT'].includes(e.target.tagName)||e.metaKey||e.altKey||e.ctrlKey)return;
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
