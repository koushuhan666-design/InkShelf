'use strict';
let workId=null,workList=[],descending=false,batch=0,homeY=0;
const activeWork=()=>workList.find(w=>w.books.some(b=>b.id===workId));
const numberLabel=i=>String(i+1).padStart(3,'0');
function chapterNumber(b){
 const m=(b.info.volume||b.title).match(/(?:第\s*|vol(?:ume)?[. ]*|ch(?:apter)?[. ]*)([零〇一二三四五六七八九十百两千\d.]+)/i);
 let s=b.info.number||m?.[1]||b.title.match(/(?:^|[\s_【\[-])(\d+(?:\.\d+)?)/)?.[1];
 if(!s)return null;
 if(Number.isFinite(+s))return +s;
 let result=0,d=0;
 for(let c of s){let unit={十:10,百:100,千:1000}[c];if(unit){result+=(d||1)*unit;d=0}else d=d*10+Math.max(0,'零一二三四五六七八九'.indexOf(c==='两'?'二':c))}
 return result+d
}
const sourceReady=b=>!!loc(b)?.online&&b.sourceOK!==false;
function madeLabel(w){
 const count=w.episodes.filter(e=>e.made).length;
 return count===0?'':count===w.episodes.length?'已制作':'已制作 '+count+'/'+w.episodes.length
}
function groupBooks(){
 const grouped=new Map();
 for(const b of books){
  const k=b.demo+'|'+(b.series?'series:'+b.series.normalize('NFKC').toLowerCase().trim():'file:'+b.id);
  if(!grouped.has(k))grouped.set(k,[]);
  grouped.get(k).push(b)
 }
 return [...grouped.values()].map(items=>{
  items.reverse();
  if(!items[0].demo)items.sort((a,b)=>{
   const av=a.info.volume||'',bv=b.info.volume||'';
   if(av&&av===bv&&(a.info.part||b.info.part))return (a.info.part||0)-(b.info.part||0)||a.title.localeCompare(b.title,'zh-CN',{numeric:true});
   return (chapterNumber(a)??1e9)-(chapterNumber(b)??1e9)||av.localeCompare(bv,'zh-CN',{numeric:true})||a.title.localeCompare(b.title,'zh-CN',{numeric:true})
  });
  const first=items[0],cover=items.find(b=>b.info.front)||first,name=first.series||first.title;
  const author=items.find(b=>b.info.author)?.info.author||'',summary=items.reduce((best,b)=>best.length>=(b.info.summary||'').length?best:b.info.summary,'');

  const groupedFiles=new Map();
  for(const file of items){
   if(!groupedFiles.has(file.variant))groupedFiles.set(file.variant,[]);
   groupedFiles.get(file.variant).push(file)
  }
  const allEpisodes=[];
  for(const variants of groupedFiles.values()){
   const b=variants.slice().sort((a,b)=>Number(sourceReady(b))-Number(sourceReady(a))||b.stamp-a.stamp||Number(b.format==='EPUB')-Number(a.format==='EPUB'))[0];
   let label=b.title;
   if(b.title.startsWith(name)&&b.title.length>name.length)label=b.title.slice(name.length).replace(/^[\s·_\-]+/,'')||b.title;
   const toc=b.info.toc||[];
   if(toc.length>1)toc.forEach((entry,k)=>allEpisodes.push({b,variants,start:entry.page,end:(toc[k+1]?.page||b.pages+1)-1,label:(items.length>1?label+' · ':'')+entry.title}));
   else allEpisodes.push({b,variants,start:1,end:b.pages,label:b.info.chapterLabels?.['1']||label})
  }
  const removed=[],episodes=[];
  for(const e of allEpisodes){
   const linked=e.variants.filter(v=>v.pages===e.b.pages);
   const matches=([a,z])=>a===e.start&&z===e.end;
   const deleted=linked.some(v=>v.hiddenRanges?.some(matches));
   const sent=linked.flatMap(v=>v.sentRanges||[]).filter(matches).sort((a,b)=>a[3]-b[3]||b[2]-a[2]);
   e.sent=sent[0];
   (deleted?removed:episodes).push(e)
  }
  const outputs=items.flatMap(owner=>owner.exports.filter(f=>f.available&&f.master!==false&&!/-(?:网传|邮件)(?:-第\d+册|Q\d+)\.epub$/.test(f.name)).map(file=>({owner,file})));
  episodes.forEach((e,i)=>{
   e.index=i;
   e.outputs=outputs.filter(({owner,file})=>e.variants.some(v=>{
    if(v.pages!==e.b.pages)return false;
    if(file.selection?.length)return file.selection.some(([id,a,z])=>id===v.id&&a===e.start&&z===e.end);
    return file.members?file.members.length===file.chapters&&file.members.includes(v.id)&&e.start===1&&e.end===v.pages:owner.id===v.id
   }));e.made=e.outputs.length>0
  });
  const recent=episodes.filter(e=>e.b.read>=e.start&&e.b.read<=e.end).sort((a,b)=>b.b.stamp-a.b.stamp)[0];
  const resume=recent||episodes[0];
  const volumes=new Set(items.map(x=>x.info.volume).filter(Boolean));
  const volumesOnly=volumes.size&&items.every(x=>x.format==='PDF'&&x.info.volume);
  const unit=volumesOnly&&items.length===episodes.length?'份':'话';
  const countText=removed.length?'共 '+episodes.length+' '+unit:volumesOnly?(volumes.size===1&&volumes.has('分段')?'1 册':volumes.size+' 卷')+' · '+items.length+' 份 PDF':episodes.length>1?'共 '+episodes.length+' 话':'单行本';
  return {name,cover,unit,countText,books:items,author,summary,episodes,removed,resume,stamp:recent?.b.stamp||0,private:first.private,demo:first.demo}
 })
}
function artFor(b,title,detail=false){
 const el=node(detail?'div':'button','cover'),im=node('img');
 im.alt='';im.loading=detail?'eager':'lazy';el.append(im);
 const note=(symbol,label)=>{const over=node('span','veil');over.append(icon(symbol),node('span','',label));el.append(over)};
 if(!loc(b).online)note('drive','存储位置离线');
 else{
  if(b.private){note('eyeoff','悬停查看封面');hoverCover(el,b)}
  im.onerror=()=>{if(!el.querySelector('.veil'))note('drive','封面暂不可用')};
  im.src='cover/'+b.id
 }
 if(!detail){
  el.ariaLabel='作品详情 · '+title;el.onclick=()=>enterWork(b)
 }
 return el
}
const quick=$('workMenu');
let menuSource=null;
function closeQuick(focus=false){
 const src=menuSource;menuSource=null;
 if(!src)return;
 src.setAttribute('aria-expanded','false');quick.hidden=true;quick.replaceChildren();
 if(focus)src.focus({preventScroll:true})
}
function showQuick(w,trigger,x,y){
 closeQuick();closeHistory();clearCovers();
 const b=w.cover;
 menuSource=trigger;trigger.setAttribute('aria-expanded','true');
 const item=(title,run,disabled=false,danger=false,reason="")=>{
  const btn=node('button',danger?'danger':'',title);btn.type='button';btn.disabled=!!disabled;
  if(disabled&&reason)btn.title=reason;
  btn.setAttribute('role','menuitem');btn.onclick=()=>{
   closeQuick(true);
   if(workList.includes(w)&&!workId)run()
  };
  quick.append(btn)
 };
 item(w.stamp?'继续阅读':'开始阅读',()=>{enterWork(b);playEpisode(w,w.resume)},!canRead(w,w.resume));
 item('提前超分…',()=>{enterWork(b);$('allChapters').checked=true;$('allChapters').onchange();prepareSR(w,w.episodes)},!w.episodes.length||w.episodes.some(e=>!sourceReady(e.b)||busy(e.b))||!!srTask?.active);
 item(w.episodes.length?'选章制作或发送…':'恢复章节…',()=>{
  enterWork(b);
  if(!w.episodes.length)$('removedChapters').open=true;
  const target=$('episodes').querySelector('input')||$('removedChapters');
  target.focus();target.scrollIntoView({block:'center'})
 });
 quick.append(node('hr'));
 item('添加章节…',()=>{enterWork(b);beginImport()},!!w.demo,false,'请导入自己的漫画后添加章节');
 item('编辑资料…',()=>{enterWork(b);$('describe').click()});
 if(w.books.length===1)item('编辑文件…',()=>editBook(b));
 else item('管理文件…',()=>chooseBook(w));
 quick.append(node('hr'));
 item('删除整部作品…',()=>removeWork(w),w.books.some(busy)||!!srTask?.active,true,'请等待处理完成');
 quick.hidden=false;
 quick.style.left=Math.max(8,Math.min(x,innerWidth-quick.offsetWidth-8))+'px';
 quick.style.top=Math.max(8,Math.min(y,innerHeight-quick.offsetHeight-8))+'px';
 quick.querySelector('button:enabled')?.focus({preventScroll:true})
}
async function removeWork(w){
 const b=w.cover,scope=mode,stamp=rev;
 const summary='将整部《'+w.name+'》移入「已删除作品」？\n\n包含 '+w.books.length+' 个文件、'+w.episodes.length+' 个当前章节。原稿、成品和进度都会保留。可在书架底部恢复。';
 if(!confirm(summary)||stamp!==rev||!workList.includes(w))return;
 await auth(b);if(stamp!==rev||scope!==mode||!workList.includes(w))return;
 await api(link('remove-work/'+b.id,b.id),{members:w.books.map(v=>v.id)});
 if(stamp!==rev)return;
 for(const v of w.books){delete tokens[v.id];importedResults.delete(v.id);queuedImports[scope].delete(v.id)}
 closeHistory();await refresh();
 if(stamp===rev)notify('已删除整部作品，可在书架底部恢复')
}
function renderRemovedWorks(items){
 const panel=$('removedWorks'),list=$('removedWorksList'),scope=mode;
 panel.hidden=!items.length;
 if(!items.length)panel.open=false;
 panel.querySelector('summary').textContent=items.length?'已删除作品（'+items.length+'）':'';
 list.replaceChildren(...items.map(row=>{
  const line=node('div','row'),restore=node('button','text spacer','恢复');
  line.append(node('span','',row.title),node('small','',row.count+' 个文件'+(row.demo?' · 样书':'')),restore);
  restore.onclick=async()=>{
   if(mode!==scope)return;
   restore.disabled=true;
   try{
    const request={mode:scope,batch:row.batch};
    const result=await api('restore-work',request);
    if(mode!==scope)return;
    if(result.merge){
     if(!confirm('书架上已有同名作品，恢复后将归入同一封面。继续恢复？'))return;
     await api('restore-work',{...request,merge:true})
    }
    if(mode!==scope)return;
    $('search').value='';await refresh();notify('已恢复到书架')
   }finally{restore.disabled=false}
  };
  return line
 }))
}
function chooseBook(w){
 const sel=$('pickMember'),btn=$('confirmMember');
 sel.replaceChildren(...w.books.map(b=>new Option(b.title+' · '+b.format+' · '+b.pages+' 页',b.id)));
 if(w.books.length>1)sel.selectedIndex=-1;
 const selected=()=>w.books.find(b=>b.id===sel.value);
 sel.onchange=()=>{
  const b=selected();btn.disabled=!b||busy(b);
  $('memberNote').textContent=!b?'请选择一个文件。一次只处理所选文件。':busy(b)?'正在处理中，请稍后再试。':'此文件含 '+w.episodes.filter(e=>e.variants.includes(b)).length+' 个章节 · '+size(b.bytes)+' · '+(b.sealed?'已加密':'普通文件')
 };
 sel.onchange();
 btn.onclick=()=>{
  const b=selected();if(!b||busy(b)||btn.disabled)return;
  $('memberBox').close();editBook(b)
 };
 modal('memberBox')
}
$('memberBox').onclose=()=>{$('pickMember').replaceChildren();$('memberNote').textContent='';$('pickMember').onchange=$('confirmMember').onclick=null};
function addQuick(card,wrap,w){
 const trigger=node('button','quickTrigger');trigger.append(icon('more'));trigger.title='更多操作';
 trigger.ariaLabel='更多操作 · '+w.name;trigger.setAttribute('aria-haspopup','menu');trigger.setAttribute('aria-expanded','false');
 trigger.onclick=()=>{
  if(menuSource===trigger){closeQuick(true);return}
  const rect=trigger.getBoundingClientRect();showQuick(w,trigger,rect.right-186,rect.bottom+5)
 };
 card.oncontextmenu=e=>{e.preventDefault();showQuick(w,trigger,e.clientX,e.clientY)};
 card.onkeydown=e=>{if(e.key==='ContextMenu'||e.shiftKey&&e.key==='F10'){e.preventDefault();trigger.click()}};
 wrap.append(trigger)
}
quick.onkeydown=e=>{
 const options=[...quick.querySelectorAll('button:enabled')],i=options.indexOf(document.activeElement);
 if(e.key==='Escape'||e.key==='Tab'){e.preventDefault();closeQuick(true);return}
 const to={ArrowDown:i+1,ArrowUp:i-1,Home:0,End:options.length-1}[e.key];
 if(to!==undefined){e.preventDefault();options[(to+options.length)%options.length].focus()}
};
document.addEventListener('pointerdown',e=>{if(menuSource&&!quick.contains(e.target)&&!menuSource.contains(e.target))closeQuick()},true);
for(const event of ['blur','scroll','resize'])window.addEventListener(event,()=>closeQuick());

function drawWorks(){
 closeQuick();
 clearCovers();
 workList=groupBooks();
 if(!$('recentPanel').hidden)drawHistory();
 $('workNames').replaceChildren(...workList.filter(w=>!w.demo).map(w=>new Option(w.name,w.name)));
 if(workId&&!activeWork()){workId=null;$('home').hidden=false;$('workView').hidden=true}
 if(workId){drawDetail(activeWork());return}
 let q=$('search').value.toLowerCase().trim();
 const list=workList.filter(w=>(w.name+' '+w.author+' '+w.books.map(b=>b.title+' '+(b.info.importTitle||'')).join(' ')).toLowerCase().includes(q));
 if(byName)list.sort((a,b)=>a.name.localeCompare(b.name,'zh-CN',{numeric:true}));
 $('number').textContent=list.length+' 部';
 const area=$('grid');area.replaceChildren();
 if(!list.length){
  if(q){
   const el=node('div','empty');el.append(icon('search'),node('h3','','没有匹配的作品'),node('p','','可以搜索书名、作者或章节。'));
   const reset=node('button','text','清除搜索');reset.onclick=()=>{$('search').value='';drawWorks();$('search').focus()};el.append(reset);area.append(el);return
  }
  const pane=node('button','empty dropTarget');
  pane.innerHTML='<svg aria-hidden="true" viewBox="0 0 182 104" fill="none" stroke-linecap="round" stroke-linejoin="round"><ellipse cx="91" cy="91" rx="81" ry="5" fill="#e6ece5"/><g stroke="#376856" stroke-width="1.8"><rect x="30" y="26" width="17" height="61" rx="3" fill="#b4d1bf"/><rect x="47" y="15" width="21" height="72" rx="3" fill="#356854"/><rect x="68" y="31" width="14" height="56" rx="2" fill="#fffdf5"/><path d="M34 34h9m-9 4h9m-9 41h9m29-37h6m-6 34h6"/><path stroke="#f5f8e9" d="M53 26h9m-9 4h9m-5 10v18m-4 19h9"/><g transform="rotate(-16 102 86)"><rect x="98" y="21" width="18" height="66" rx="2" fill="#ebd5af"/><path d="M103 29h8m-8 5h8m-8 44h8"/></g><path fill="#fffdf5" d="M127 65h24l-4 19q-1 3-4 3h-8q-3 0-4-3Z"/><path d="M139 65v-17m0 13 8-11m-8 8-7-6"/><path fill="#94b7a2" d="M138 50q-1-18 12-22 1 15-12 22Zm-2 6q-13-1-17-14 11 1 17 14Zm9-1q3-11 15-11-4 11-15 11Z"/><path d="M18 88h146"/></g></svg>';
  pane.append(node('span','dropTitle','拖入漫画，或点此选择文件'),node('span','dropTypes','EPUB　 PDF　 ZIP　 CBZ'));
  pane.onclick=()=>{beginImport();$('files').click()};area.append(pane);return
 }
 let row=node('div','collection');area.append(row);
 for(const w of list){
  const card=node('div','card'),b=w.cover,wrap=node('div','art'),info=node('button','titleLink'),n=w.episodes.length;
  const pic=artFor(b,w.name);wrap.append(pic);
  const labelMade=madeLabel(w);if(labelMade){
   const badge=node('span','madeBadge',labelMade);badge.prepend(icon('check'));wrap.append(badge)
  }
  if(b.private){
   const toc=node('button','coverToc','目录 ›');toc.ariaLabel='查看目录 · '+w.name;toc.onclick=()=>enterWork(b);wrap.append(toc);
  }
  const title=node('span','bookname',w.name),hint=node('span','chapterCount',w.countText);
  const line=node('span','row');line.append(title,hint);
  let sub=w.stamp?'读至 '+(n>1?'第 '+(w.resume.index+1)+' '+w.unit+' · ':'')+'第 '+w.resume.b.read+' 页':w.demo?'墨架试读集':w.author||[...new Set(w.books.map(x=>x.format))].join(' / ')+' · '+w.episodes.reduce((sum,e)=>sum+e.end-e.start+1,0)+' 页';
  if(importedResults.has(b.id))sub=lookupLabel(w)+' · '+sub;
  info.append(line,node('small','',sub));info.title=w.name+' · 查看作品详情';info.onclick=()=>enterWork(b);
  addQuick(card,wrap,w);card.append(wrap,info);row.append(card)
 }
}
function enterWork(b){
 closeHistory();clearCovers();
 chosenEpisodes.clear();
 homeY=window.scrollY;workId=b.id;descending=false;
 const w=activeWork();batch=Math.floor((w.resume?.index||0)/50);$('removedChapters').open=false;
 $('home').hidden=true;$('workView').hidden=false;$('grid').replaceChildren();drawDetail(w);window.scrollTo(0,0)
}
function leaveWork(){
 closeQuick();
 chosenEpisodes.clear();
 conceal();workId=null;$('workView').hidden=true;$('home').hidden=false;
 $('workArt').replaceChildren();$('episodes').replaceChildren();$('removedList').replaceChildren();draw();window.scrollTo(0,homeY)
}
function playEpisode(w,e,force=false){
 return readPreferred(w,e,force)
}
function drawDetail(w){
 closeQuick();
 const b=w.cover,eps=w.episodes,N=eps.length;
 $('workTitle').textContent=$('crumb').textContent=w.name;
 if(hoveredCover?.el.closest('#workArt'))clearCovers();
 $('workArt').replaceChildren(artFor(b,w.name,true));
 $('author').textContent=w.author?'作者　'+w.author:'';$('author').hidden=!w.author;
 $('facts').replaceChildren(...[w.countText,...(madeLabel(w)?[madeLabel(w)]:[]),eps.reduce((n,e)=>n+e.end-e.start+1,0)+' 页',[...new Set(w.books.map(x=>x.format))].join(' / '),w.private?'秘密书架':'普通书架'].map(t=>node('span','badge',t)));
 $('summary').textContent=w.summary;$('summary').hidden=!w.summary;
 const ep=w.resume;
 $('resume').hidden=!ep;
 $('removedChapters').hidden=!w.removed.length;
 $('removedChapters').querySelector('summary').textContent='已删除章节（'+w.removed.length+'）';
 $('removedList').replaceChildren(...w.removed.map(e=>{
  const line=node('div','row'),restore=node('button','text spacer','恢复');
  line.append(node('span','',e.label),restore);
  restore.onclick=()=>changeVisibility(e,false,restore);
  return line
 }));
 if(!N)$('removedChapters').open=true;
 $('resume').textContent=(w.stamp?'继续阅读':'开始阅读')+(N>1?'　'+'第 '+(ep.index+1)+' '+w.unit:'')+(w.stamp?' · P'+ep.b.read:'');
 $('resume').onclick=()=>playEpisode(w,ep);$('resume').disabled=!canRead(w,ep);
 $('append').disabled=!!w.demo;$('append').title=w.demo?'请导入自己的漫画后添加章节':'';showLookupResult(w);
 $('countChapters').textContent=N===1&&!w.removed.length&&eps[0].b.format==='EPUB'?'全书 · '+eps[0].b.pages+' 页':N+' '+w.unit;$('reverse').textContent=descending?'↓ 倒序':'↑ 正序';$('reverse').hidden=N<=1;
 $('allChapters').parentElement.hidden=N<=1;
 $('batches').replaceChildren();batch=Math.max(0,Math.min(batch,Math.floor((N-1)/50)));
 if(N>50)for(let i=0;i<N;i+=50){
  const btn=node('button',batch===i/50?'chosen':'', (i+1)+' – '+Math.min(i+50,N));
  btn.onclick=()=>{batch=i/50;drawDetail(w)};$('batches').append(btn)
 }
 $('episodes').replaceChildren();
 let list=(descending?[...eps].reverse():eps).slice(batch*50,batch*50+50);
 let lastVol='';
 for(const e of list){
  const vol=e.b.info.volume||'';
  if(vol&&vol!==lastVol){
   const parts=new Set(eps.filter(x=>x.b.info.volume===vol&&x.b.info.part).map(x=>x.b.id)).size;
   $('episodes').append(node('div','volumeBar',(vol==='分段'?'同一本书':vol)+(parts?' · '+parts+' 个分段':'')))
  }else if(!vol&&lastVol)$('episodes').append(node('div','volumeBar','其他章节'));
  lastVol=vol;
  const item=node('div','episode'+(w.stamp&&ep.index===e.index?' selected':'')),button=node('button','chapterOpen'),info=node('span','fileMeta');
  const f=e.b,online=sourceReady(f);
  const partLabel=f.info.part?(f.info.partName||('分段 '+f.info.part))+' · ':'';
  const sub=online?(f.read>=e.start&&f.read<=e.end?'读至 P'+f.read:f.read>e.end?'已读':(e.end-e.start+1)+' 页'):loc(f)?.online?'原稿不可用':'已离线';
  info.append(node('b','',e.label),node('small','',partLabel+e.variants.map(v=>v.format).join(' / ')+' · '+sub));
  const states=node('span','chapterStates');
  if(busy(f))states.append(node('span','',f.status));
  if(e.made)states.append(node('span','','已制作'));
  if(e.sent){
   const sent=node('span',e.sent[3]?'incomplete':'',e.sent[3]?'分册待核对':'已发送');
   sent.title=new Date(e.sent[2]).toLocaleString('zh-CN')+' · '+(e.sent[3]?'仅部分分册已提交，请核对邮箱':'发件服务器已接受邮件，Kindle 入库待确认');
   states.append(sent)
  }
  info.append(states);
  button.append(node('span','ordinal',numberLabel(e.index)),info);button.title=e.label;button.disabled=!canRead(w,e);
  button.onclick=()=>playEpisode(w,e);
  const menu=node('button','plain chapterMenu');menu.append(icon('more'));menu.ariaLabel='章节操作 · '+e.label;
  menu.setAttribute('aria-haspopup','menu');menu.setAttribute('aria-expanded','false');
  menu.title='章节操作';
  menu.onclick=()=>chapterActions(e,menu);
  item.oncontextmenu=event=>{if(!menu.hidden&&!item.querySelector('input[type=text]')){event.preventDefault();chapterActions(e,menu)}};
  const tick=node('label','epTick'),check=node('input');check.type='checkbox';check.ariaLabel='选择 '+numberLabel(e.index)+' '+e.label;
  check.checked=chosenEpisodes.has(episodeKey(e));check.onchange=()=>{
   if(check.checked)chosenEpisodes.add(episodeKey(e));else chosenEpisodes.delete(episodeKey(e));syncChoice(w)
  };
  tick.append(check);item.append(tick,button,menu);$('episodes').append(item)
 }
 syncChoice(w);workResults(w);loadChapterSR(w,list)
}
let srCheckRev=0;
async function loadChapterSR(w,list){
 const seq=++srCheckRev;
 if(!list.length)return;
 const entries=[...$('episodes').querySelectorAll('.chapterStates')];
 try{
  const {counts}=await api('chapter-sr',{mode,...chapterRequest(list)});
  if(seq!==srCheckRev||w!==activeWork())return;
  counts.forEach((total,i)=>{
   if(!total)return;
   const e=list[i],pages=e.end-e.start+1;
   const state=node('span','srFlag',total===pages?'已超分':'超分 '+total+'/'+pages);
   state.title='原稿已缓存 '+total+' / '+pages+' 页';entries[i].append(state)
  })
 }catch{/* Unknown cache state should never be reported as complete. */}
}
async function changeVisibility(e,hide,btn){
 const b=e.b,work=workId;
 if(hide&&!confirm('从目录删除「'+e.label+'」？\n\n只移除本章'+(e.variants.length>1?'及其关联版本':'')+'，原文件、已制作的 EPUB 和其他章节都会保留。可在「已删除章节」恢复。'))return;
 btn.disabled=true;
 try{
  await auth(b);if(workId!==work||!work)return;
  await api(link('chapter-visibility/'+b.id,b.id),{start:e.start,end:e.end,hide,members:e.variants.map(v=>v.id)});
  closeQuick();
  chosenEpisodes.delete(episodeKey(e));await refresh();
  if(workId===work)notify(hide?'已从目录删除，可在「已删除章节」恢复':'章节已恢复')
 }finally{btn.disabled=false}
}
async function removeOutput(owner,file,btn){
 const w=activeWork();if(!w)return;
 const names=(file.selection||[]).map(([id,a,z])=>{
  const ep=[...w.episodes,...w.removed].find(e=>e.start===a&&e.end===z&&e.variants.some(v=>v.id===id));
  return ep?.label||'原稿第 '+a+'–'+z+' 页'
 });
 if(!names.length)for(const e of w.episodes)if(e.outputs.some(x=>x.file===file))names.push(e.label);
 const count=Math.max(names.length,file.chapters||1);
 const scope=(count>1?'这是包含 '+count+' 话的合订本，删除会影响整份 EPUB。':'')+
  (names.length?'\n'+names.slice(0,6).join('、')+(names.length>6?' 等':''):'');
 if(!confirm('删除成品「'+file.name+'」？\n'+scope+'\n\n这份 EPUB 会从书库磁盘删除，无法撤销。原稿、超分缓存和已发送的副本会保留。'))return;
 btn.disabled=true;
 try{
  await auth(owner);if(workId===null||!activeWork()?.books.some(b=>b.id===owner.id))return;
  const res=await api(link('remove-output/'+owner.id,owner.id),{name:file.name,digest:file.digest,selection:file.selection||[],members:file.members||[]});
  closeQuick();await refresh();notify(res.warning||'已删除这份 EPUB，原稿已保留')
 }finally{btn.disabled=false}
}
function inlineForm(trigger){
 const card=trigger.closest('.episode');
 const prior=$('episodes').querySelector('.inlineRename');
 if(prior)prior.querySelector('button[type=button]').click();
 const previous=[...card.children],form=node('form','inlineRename');
 const cancel=node('button','','×');cancel.type='button';cancel.title=cancel.ariaLabel='取消';
 const restore=()=>{card.replaceChildren(...previous);trigger.focus({preventScroll:true})};
 cancel.onclick=restore;
 form.onkeydown=event=>{if(event.key==='Escape'&&!event.isComposing){event.preventDefault();event.stopPropagation();restore()}};
 card.replaceChildren(form);return {form,restore,cancel}
}
function chooseOutput(e,trigger){
 const {form,restore,cancel}=inlineForm(trigger);
 const files=node('select');files.ariaLabel='选择要删除的成品';
 files.add(new Option('选择要删除的 EPUB…',''));
 e.outputs.forEach(({file},i)=>files.add(new Option(file.name+' · '+size(file.size),i)));
 files.onchange=()=>{
  if(!files.value)return;
  const {owner,file}=e.outputs[+files.value];restore();
  return removeOutput(owner,file,trigger)
 };
 form.append(files,cancel);files.focus()
}
function renameInline(e,trigger){
 const b=e.b,card=trigger.closest('.episode');
 if(!card)return;
 const {form,cancel,restore}=inlineForm(trigger);
 const input=node('input'),save=node('button','','✓');
 input.type='text';input.id='partName';input.ariaLabel='章节名称';input.maxLength=100;
 const old=b.info.toc?.length>1?b.info.toc.find(t=>t.page===e.start)?.title||e.label:e.label;
 input.value=old;
 save.type='submit';save.id='savePart';save.title=save.ariaLabel='保存名称';
 form.onsubmit=async event=>{
  event.preventDefault();
  const title=input.value.trim();
  if(!title){input.focus();return notify('请填写章节名称')}
  if(title===old)return restore();
  save.disabled=cancel.disabled=true;
  try{
   await auth(b);if(!form.isConnected)return;
   await api(link('chapter-title/'+b.id,b.id),{start:e.start,end:e.end,title});
   await refresh();if(form.isConnected)restore()
  }finally{save.disabled=cancel.disabled=false}
 };
 form.append(input,save,cancel);card.replaceChildren(form);input.select()
}
function chapterActions(e,trigger){
 if(menuSource===trigger)return closeQuick(true);
 closeQuick();closeHistory();clearCovers();
 menuSource=trigger;trigger.setAttribute('aria-expanded','true');
 const blocked=e.variants.some(busy)||!!srTask?.active;
 const add=(title,fn,disabled=false,danger=false)=>{
  const btn=node('button',danger?'danger':'',title);btn.type='button';btn.disabled=disabled;
  btn.setAttribute('role','menuitem');
  btn.onclick=()=>{
   closeQuick(true);
   if(activeWork()?.episodes.includes(e))return fn(btn)
  };
  quick.append(btn);return btn
 };
 const place=()=>{
  quick.hidden=false;
  const r=trigger.getBoundingClientRect(),h=quick.offsetHeight;
  quick.style.left=Math.max(8,Math.min(r.right-quick.offsetWidth,innerWidth-quick.offsetWidth-8))+'px';
  quick.style.top=Math.max(8,r.bottom+h+12<=innerHeight?r.bottom+4:r.top-h-4)+'px';
  quick.querySelector('button:enabled')?.focus({preventScroll:true})
 };
 add('重命名',()=>renameInline(e,trigger),blocked).id='renameChapter';
 const output=e.outputs.find(({owner,file})=>!owner.sealed&&!owner.private&&!file.sealed);
 if(!e.b.private&&(output||!e.b.sealed)){
  const {owner,file}=output||{owner:e.b};
  const show=add('打开文件夹',async()=>{
   const x=await api(link('show-file/'+owner.id,owner.id),{name:file?.name||'',digest:file?.digest||''});
   if(activeWork()?.books.some(b=>b.id===owner.id))native('reveal',x.path)
  },!output&&(!!owner.demo||!sourceReady(owner)));
  show.title=file?'定位成品 · '+file.name:owner.demo?'样书原稿内置，制作 EPUB 后可定位成品':'定位原稿'
 }else if(e.b.demo){
  add('打开文件夹',()=>{},true).title='秘密书架仅在墨架内查看'
 }
 if(e.outputs.length){
  add('删除成品…',btn=>{
   if(e.outputs.length>1)return chooseOutput(e,trigger);
   const {owner,file}=e.outputs[0];
   return removeOutput(owner,file,btn)
  },blocked||e.outputs.some(x=>busy(x.owner)),true).id='removeOutput'
 }else if(e.b.demo){
  const empty=add('删除成品…',()=>{},true,true);empty.title='本章尚未制作 EPUB'
 }
 quick.append(node('hr'));
 add('删除本章…',btn=>changeVisibility(e,true,btn),blocked,true).id='removeChapter'
 place()
}
function versionControls(f){
 const group=books.filter(v=>v.variant===f.variant&&v.private===f.private);
 const list=$('formats');list.replaceChildren();
 const other=books.filter(v=>!v.demo&&v.variant!==f.variant&&v.private===f.private&&(v.format==='EPUB')!==(f.format==='EPUB'));
 $('linkedEdit').open=false;$('linkedEdit').hidden=!f.demo&&!other.length&&group.length<2;
 if(f.demo){
  $('pairChoice').hidden=true;
  list.append(node('p','','样书不能关联个人文件。导入同一本漫画的 EPUB 和其他格式后，可在这里管理版本。'));
  return
 }
 $('pairChoice').hidden=group.length>1;
 if(group.length>1){
  list.append(node('p','',group.map(v=>v.format).join(' / ')+' · 各版本分别保留阅读进度。'));
  const detach=node('button','text','解除本文件的关联');
  detach.onclick=async()=>{
   if(!confirm('解除整份文件的关联？原文件和其他章节都会保留。'))return;
   await api('pair/'+f.id,{target:''});$('editBox').close();await refresh()
  };
  list.append(detach)
 }
 const target=$('pairTarget');
 target.replaceChildren(new Option('选择另一个文件…',''),...other.map(v=>new Option([v.series,v.title,v.format,v.pages+' 页'].filter(Boolean).join(' · '),v.id)));
 target.onchange=async()=>{
  const id=target.value;if(!id)return;
  if(!confirm('关联为同一本书的不同格式？会影响文件内所有章节，原文件都会保留。')){target.value='';return}
  await api('pair/'+f.id,{target:id});$('editBox').close();await refresh()
 }
}
$('editBox').addEventListener('close',()=>{$('pairTarget').replaceChildren();$('formats').replaceChildren();$('pairTarget').onchange=null});
$('homeBack').onclick=leaveWork;$('append').onclick=beginImport;
$('reverse').onclick=()=>{descending=!descending;batch=0;drawDetail(activeWork())};
$('describe').onclick=()=>{
 const w=activeWork();
 resetLookup();$('metadataSearch').open=false;$('metadataQuery').value=w.name.trim().slice(0,80);
 $('metadataPrivacy').textContent=(w.private?'秘密书架 · ':'')+'可先编辑提交给 Bangumi 的搜索词。'+(activeAI.manualAI&&activeAI.enabled&&activeAI.base?'查不到时，'+(w.private?'每次经确认才会':'将自动')+'把第一页发送到 '+activeAI.base+'。':'');
 $('metaName').value=w.name;$('metaAuthor').value=w.author;$('metaSummary').value=w.summary;
 $('metaCover').replaceChildren(...w.books.map(b=>new Option(b.title+' · '+b.format,b.id)));$('metaCover').value=w.cover.id;modal('describeBox')
};
$('saveMeta').onclick=async()=>{
 const w=activeWork(),name=$('metaName').value.trim();
 if(!name)return notify('请填写作品名');
 if(name!==w.name&&workList.some(x=>x!==w&&x.demo===w.demo&&x.name===name)&&!confirm('已有同名作品，确认将这些章节合并？'))return;
 await api('describe/'+w.cover.id,{ids:w.books.map(b=>b.id),name,author:$('metaAuthor').value,summary:$('metaSummary').value,cover:$('metaCover').value});
 importedResults.delete(w.cover.id);$('describeBox').close();await refresh()
};

const chosenEpisodes=new Set();
const episodeKey=e=>e.b.variant+'-'+e.start+'-'+e.end;
const selectedChapters=w=>w.episodes.filter(e=>chosenEpisodes.has(episodeKey(e)));
const makeForm=$('options').cloneNode(true);
makeForm.id='collectionOptions';
$('collectionSettings').append(makeForm);
let converting=false,pendingCollection=null;
const workflowForm=$('workflowForm');
for(const [name,id] of Object.entries({version:'readerVersion',direction:'direction',spread:'layout',sr:'srModel',srTone:'srTone'})){
 const dest=workflowForm.elements.namedItem(name);
 for(const option of $(id).options)dest.append(option.cloneNode(true))
}
for(const child of $('options').children){
 if(!child.classList.contains('reuseHint'))$('buildDefaults').append(child.cloneNode(true))
}
function applyBuildDefaults(form,values=workflow){
 form.reset();
 for(const el of form.elements){
  if(!el.name||!(el.name in values))continue;
  el.disabled=false;
  if(el.type==='checkbox')el.checked=!!values[el.name];
  else el.value=values[el.name]
 }
}
$('openWorkflow').onclick=()=>{
 applyBuildDefaults(workflowForm,{...workflow,version:readerVersion});
 modal('workflowBox');workflowForm.querySelector('.workflowFields').scrollTop=0
};
$('resetWorkflow').onclick=()=>workflowForm.reset();
workflowForm.onsubmit=async ev=>{
 ev.preventDefault();
 const data=Object.fromEntries(new FormData(workflowForm));
 for(const el of workflowForm.querySelectorAll('input[type="checkbox"]'))data[el.name]=el.checked;
 data.quality=+data.quality;
 const v=await api('workflow',data);
 workflow=v.defaults;readerVersion=v.readerVersion;
 $('workflowBox').close();notify('已保存阅读和制作偏好');await refresh()
};
function syncChoice(w){
 const list=selectedChapters(w),n=list.length;
 $('allChapters').checked=n>0&&n===w.episodes.length;
 $('allChapters').indeterminate=n>0&&n<w.episodes.length;
 $('pickCount').textContent=n?'已选 '+n+' '+w.unit:'';
 $('selectionHint').textContent=n?'':'点章节名阅读，勾选后可超分、制作或发送。';
 const checking=!w.demo&&n>0,missing=checking||list.some(e=>!sourceReady(e.b));
 if(!w.episodes.length)$('selectionHint').textContent='目录为空，可在「已删除章节」恢复。';
 const blocked=converting||w.books.some(busy);
 $('srPicked').disabled=!n||missing||blocked||!!srTask?.active;
 $('makePicked').disabled=!n||missing||blocked;
 $('sendPicked').disabled=!n||missing||blocked||!!w.demo;
 $('makePicked').textContent=n&&list.every(e=>e.made)?'重新制作 EPUB':'制作 EPUB';
 if(n)$('selectionHint').textContent=blocked?'正在处理，请稍后再试。':w.demo?'样书可试读和制作，不能发送。':'正在核对原稿与 EPUB…';
 checkDirect(w,list)
}
$('allChapters').onchange=()=>{
 const w=activeWork(),checked=$('allChapters').checked;
 chosenEpisodes.clear();
 if(checked)for(const e of w.episodes)chosenEpisodes.add(episodeKey(e));
 drawDetail(w)
};
$('makePicked').onclick=()=>prepareCollection(selectedChapters(activeWork()),false);
$('sendPicked').onclick=()=>prepareCollection(selectedChapters(activeWork()),true);
function workResults(w){
 const jobs=w.books.filter(b=>b.progress).sort((a,b)=>b.jobTime-a.jobTime);
 const job=jobs.find(busy)||(jobs[0]?.status!=='已完成'?jobs[0]:null);
 $('jobMessage').hidden=!job;
 $('jobMessage').textContent=job?.progress||'';
 $('jobMessage').classList.toggle('jobWarning',!!job&&['失败','已中断','发送未完成'].includes(job.status));
}
let directJob=null,directSeq=0,choiceSeq=0;
const chapterRequest=list=>({chapters:list.map(e=>({id:e.b.id,start:e.start,end:e.end}))});
async function checkDirect(w,list){
 const check=++choiceSeq,button=$('directOriginal');
 button.disabled=true;button.onclick=null;
 button.title=!list.length?'请先勾选章节':w.demo?'样书不支持发送':'正在检测 EPUB…';
 if(!list.length||converting||w.books.some(busy)||w.demo)return;
 const request=chapterRequest(list);
 try{
  const {choices,sourceReady:ready}=await api('direct-options',{...request,probe:true});
  if(check!==choiceSeq||workId===null||!activeWork())return;
  $('srPicked').disabled=!ready||!!srTask?.active;
  $('makePicked').disabled=$('sendPicked').disabled=!ready;
  if(!ready&&!choices.length){
   button.title=$('selectionHint').textContent='原稿或成品不可用，请检查文件和磁盘连接。';return
  }
  if(!choices.length){button.title='所选章节缺少可用的 EPUB';$('selectionHint').textContent='所选章节缺少可直接发送的 EPUB。可先制作，或检查磁盘连接。';return}
  $('selectionHint').textContent=!ready?'原稿不可用，可直接发送已有 EPUB。':'已有 EPUB，可直接发送。选择「制作并发送」会重新处理画面。';
  button.disabled=false;button.title='直接发送选中的 '+list.length+' 个章节';
  button.onclick=()=>openDirect(request,choices,list)
 }catch(e){if(check===choiceSeq)$('selectionHint').textContent=button.title=e.message}
}
async function submitWithRepeatCheck(path,data,list,valid){
 const result=await api(path,data);
 if(result.ok)return true;
 if(!result.repeats?.length||!result.proof)throw Error('发送状态有变化，请重新核对。');
 if(!valid())return false;
 const hits=result.repeats;
 const details=hits.slice(0,5).map(r=>{
  const e=list[r.index],stamp=new Date(r.stamp).toLocaleString('zh-CN',{hour12:false});
  return numberLabel(e.index)+'　'+e.label.slice(0,38)+'　'+stamp+(r.partial?'（分册未全部提交）':'')
 });
 if(hits.length>5)details.push('另有 '+(hits.length-5)+' 话');
 const warning='可能重复发送\n\n所选 '+list.length+' 话中有 '+hits.length+' 话曾向此地址提交过邮件。\n'+details.join('\n')+
  '\n\n记录仅表示发件服务器已接受邮件，Kindle 入库情况请在设备上确认。\n继续发送本次所选的全部章节吗？';
 if(!confirm(warning)||!valid())return false;
 const retry=await api(path,{...data,repeatProof:result.proof});
 if(!retry.ok)throw Error('发送记录有变化，请重新核对。');
 return true
}
function openDirect(request,choices,list){
 if(!choices.length||directJob)return;
 const w=activeWork();if(!w)return;
 directJob={request,choices,list,work:workId,mode,submitting:false};
 $('directFile').replaceChildren(...choices.map((group,i)=>new Option(group.every(e=>e.filename)?'已制作的 EPUB':group.every(e=>!e.filename)?'导入的 EPUB':i?'优先用导入的 EPUB':'优先用已制作的 EPUB',i)));
 $('directSource').hidden=choices.length<2;
 $('directPrivacy').hidden=!w.private;
 modal('directBox');loadDirect()
}
function directValid(j,seq){
 return directJob===j&&seq===directSeq&&j.work===workId&&mode===j.mode&&$('directBox').open
}
async function loadDirect(){
 const j=directJob;if(!j||j.submitting)return;
 const seq=++directSeq,entries=j.choices[+$('directFile').value];
 j.plan=null;$('directConfirm').disabled=true;$('directConfirm').textContent='确认发送';
 $('directList').replaceChildren(...j.list.map(e=>node('div','',numberLabel(e.index)+'　'+e.label)));
 $('directSize').textContent='已选 '+j.list.length+' 章 · '+entries.length+' 份 EPUB';
 $('directRecipient').textContent='';$('directNote').textContent='正在检查文件和邮件限额…';
 try{
  const grants={};
  for(const id of new Set(entries.map(e=>e.id))){
   const b=activeWork()?.books.find(x=>x.id===id);
   if(!b||!loc(b).online||busy(b))throw Error('书库离线或该书正在处理中。');
   await auth(b);if(!directValid(j,seq))return;
   if(b.private)grants[id]=tokens[id]
  }
  j.data={...j.request,entries,tokens:grants};
  const plan=await api('direct-info',j.data);
  if(!directValid(j,seq))return;
  if(!plan.address||!plan.sender){$('directNote').textContent='请先填写发件邮箱和 Kindle 收件地址。';return}
  j.plan=plan;
  $('directRecipient').textContent='发件邮箱　'+plan.sender+'\n收件地址　'+plan.address;
  for(const item of plan.plans)$('directList').append(node('div','',(item.filename?'成品 · '+item.filename:'原稿 · '+item.stem+'.epub')+' · '+size(item.size)+(item.ranges.length?' · 选取 '+item.ranges.map(r=>'P'+r.join('–')).join('、'):' · 完整文件')));
  $('directNote').textContent=(plan.split?'单册限额 '+plan.limit+' MB，超出时按原图分册。':'')+(plan.partial||plan.split?'仅封装所选内容，保留原图和阅读方向，不超分、不压缩。':'直接发送现有文件，不重新制作。')+'共 '+plan.count+' 册，每册一封邮件。';
  $('directConfirm').textContent='确认发送（'+plan.count+' 册）';
  $('directConfirm').disabled=false
 }catch(e){if(directValid(j,seq))$('directNote').textContent=e.message}
}
$('directFile').onchange=loadDirect;
$('directBox').oncancel=e=>{if(directJob?.submitting)e.preventDefault()};
$('directBox').onclose=()=>{
 directSeq++;directJob=null;$('directList').replaceChildren();$('directFile').replaceChildren();
 for(const id of ['directRecipient','directSize','directNote'])$(id).textContent=''
};
$('directConfirm').onclick=async()=>{
 const j=directJob,seq=directSeq;if(!j?.plan||j.submitting||!directValid(j,seq))return;
 const approved=j.plan;
 const w=activeWork();
 if(!w||JSON.stringify(j.request)!==JSON.stringify(chapterRequest(selectedChapters(w))))return notify('选章已经变化，请返回重新勾选。');
 j.submitting=true;
 const lock=state=>{for(const id of ['directConfirm','exitDirect','directSetup','directFile','directCancel'])$(id).disabled=state};
 lock(true);
 try{
  if(!await submitWithRepeatCheck('direct-send',{...j.data,approved},j.list,()=>directValid(j,seq)))return;
  if(directValid(j,seq)){chosenEpisodes.clear();$('directBox').close();draw();notify('已加入发送队列')}
  await refresh()
 }catch(e){if(directValid(j,seq))notify(e.message)}
 finally{j.submitting=false;lock(false)}
};

async function prepareCollection(list,send){
 if(!list.length||converting)return;
 const w=activeWork(),head=list[0],last=list.at(-1);
 const offline=list.find(e=>!loc(e.b).online);
 if(offline)return notify('「'+offline.label+'」存储位置离线，请重新连接后制作。');
 const count=list.length,pages=list.reduce((n,e)=>n+e.end-e.start+1,0);
 const span=count===1?(head.label===w.name?'':' · '+head.label):count===w.episodes.length?' · 全 '+count+' '+w.unit:
  last.index-head.index+1===count?' · 第 '+(head.index+1)+'–'+(last.index+1)+' '+w.unit:' · 选集 '+count+' '+w.unit;
 $('reviewSelection').checked=!!workflow.review;
 applyBuildDefaults(makeForm);
 const plan={list:list.map(e=>({...e,marks:{}})),send,work:workId,mode};pendingCollection=plan;
 $('collectionHeading').textContent=send?'制作并发送到 Kindle':'制作 EPUB';
 $('collectionTitle').value=(w.name+span).slice(0,80);
 $('collectionList').replaceChildren(...list.map(e=>{
  const row=node('div','row');row.append(node('span','ordinal',numberLabel(e.index)),node('b','',e.label),node('small','spacer',e.b.format+' · '+(e.end-e.start+1)+' 页'));return row
 }));
 $('collectionNote').textContent='共 '+count+' '+w.unit+' · 原稿 '+pages+' 页 · '+(count>1?'按正序合为一本，保留目录。':'只制作勾选的章节。')+'成品保存至'+(head.b.demo?'本机样书目录':label(loc(head.b)))+'。';
 const target=makeForm.elements.namedItem('target');target.value=send?'mail':workflow.target||'web';target.disabled=send;
 target.querySelector('option[value="mail"]').textContent=send?'邮件':'邮件 34 MB';
 makeForm.onchange=()=>{
  const option=k=>makeForm.elements.namedItem(k).selectedOptions[0].textContent;
  $('buildSummary').textContent=option('edition')+'　/　'+option('mode')+'　/　'+option('pair')
 };
 makeForm.onchange();$('collectionSettings').open=false;
 $('setupForSend').hidden=!send;
 $('recipientInfo').hidden=!send;$('recipientInfo').textContent=send?'正在读取 Kindle 地址…':'';
 $('submitCollection').disabled=send;
 $('reviewSelection').onchange();
 modal('collectionBox');$('collectionList').scrollTop=0;
 if(send)await updateRecipient(plan)
}
async function updateRecipient(plan){
 const w=activeWork();
 if(plan?.send&&w){
  const r=await api('recipient');
  if(pendingCollection!==plan||!$('collectionBox').open)return;
  plan.recipient=r.address;plan.sender=r.sender;
  makeForm.elements.namedItem('target').querySelector('option[value="mail"]').textContent=r.address?'邮件 '+r.limit+' MB':'邮件';
  $('recipientInfo').textContent=r.address?(w.private?'秘密书架 · 发送后邮箱和 Kindle 将保留可读副本。\n':'')+'发件邮箱　'+r.sender+'\n收件地址　'+r.address+'\n超过 '+r.limit+' MB 时压缩或分册。':'请先在「发送设置」填写邮箱，或返回选章仅制作 EPUB。';
  $('submitCollection').disabled=!r.address
 }
}
$('collectionBox').onclose=()=>{pendingCollection=null;$('collectionList').replaceChildren();$('recipientInfo').textContent=''};
$('reviewSelection').onchange=()=>{$('submitCollection').textContent=$('reviewSelection').checked?'检测并预览':pendingCollection?.send?'确认制作并发送':'开始制作'};
$('submitCollection').onclick=()=>$('reviewSelection').checked?openPrint():commitCollection();
async function commitCollection(previewToken='',pairable=false){
 const plan=pendingCollection,title=$('collectionTitle').value.trim();
 if(!plan||converting||plan.work!==workId||plan.mode!==mode)return;
 if(!title)return notify('请填写书名');
 const {list,send,recipient}=plan;
 if(send&&!recipient)return;
 converting=true;$('submitCollection').disabled=true;
 try{
  const d=Object.fromEntries(new FormData(makeForm));
  d.quality=+d.quality;d.previewToken=previewToken;d.title=title;d.send=send;d.tokens={};
  if(send){d.target='mail';d.recipient=recipient;d.sender=plan.sender;
  }
  d.chapters=list.map(e=>({id:e.b.id,start:e.start,end:e.end,label:e.label,marks:previewToken&&pairable?e.marks:{}}));
  for(const b of new Map(list.map(e=>[e.b.id,e.b])).values()){
   if(plan!==pendingCollection||mode!==plan.mode)return;
   if(b.private){await auth(b);d.tokens[b.id]=tokens[b.id]}
  }
  if(plan!==pendingCollection||mode!==plan.mode||!$('collectionBox').open)return;
  if(previewToken&&(printJob?.token!==previewToken||!$('printBox').open))return;
  if(send){
   const valid=()=>plan===pendingCollection&&mode===plan.mode&&workId===plan.work&&$('collectionBox').open&&(!previewToken||printJob?.token===previewToken&&$('printBox').open);
   if(!await submitWithRepeatCheck('collection',d,list,valid))return false
  }else await api('collection',d);
  if(plan===pendingCollection){
   chosenEpisodes.clear();$('collectionBox').close();
   notify(send?'已加入制作和发送队列':'已加入制作队列')
  }
  await refresh();return true
 }finally{
  converting=false;$('submitCollection').disabled=false;
  if(activeWork())syncChoice(activeWork())
 }
};

let visionRev=0,autoAI={sfw:false,nsfw:false},autoQueries={sfw:false,nsfw:false},savedAI={},activeAI={};
const aiNames={local:'本地 AI',openai:'OpenAI',deepseek:'DeepSeek',custom:'第三方 API'};
const aiBases={openai:'https://api.openai.com/v1',deepseek:'https://api.deepseek.com'};
function showLookupState(enabled,provider='local',base=''){
 activeAI={enabled,provider,base,manualAI:!!savedAI.manualAI};
 $('lookupSummary').textContent=enabled?'导入偏好 · '+aiNames[provider]+' 已开启':'导入偏好 · AI 已关闭'
}
function importDisclosure(){
 const priv=$('importMode').value==='nsfw',shelf=priv?'秘密书架':'普通书架';
 if(!uploading)$('submit').textContent='导入到'+shelf;
 let text=priv?'原稿和成品加密保存，封面默认模糊。':'普通文件保存在所选目录，共享用户可能看到。';
 const online=$('importOnline').checked,ai=$('importAI').checked&&activeAI.enabled;
 if(!ai)text+=online?'只联网查文字，不识图。':'本次不自动查询或识图。';
 else{
  text+=online?'先联网，查不到再':'跳过 Bangumi，直接';
  text+=!activeAI.base?'用本机模型识别第一页。':(priv?'每次经你确认后':'自动')+'把第一页发送到 '+activeAI.base+'。'
 }
 $('importDisclosure').textContent=text
}
function updateImportQuery(){
 const priv=$('importMode').value==='nsfw';
 $('importAI').disabled=!activeAI.enabled;
 $('importAI').checked=activeAI.enabled&&!!autoAI[priv?'nsfw':'sfw'];
 $('importAIText').textContent=activeAI.enabled?'自动用 AI 识别书名 · '+(activeAI.provider==='local'&&activeAI.base?'局域网':aiNames[activeAI.provider]):'自动用 AI 识别书名 · 请先在设置启用 AI';
 $('importOnline').checked=autoQueries[priv?'nsfw':'sfw'];
 $('importOnlineText').textContent=priv?'自动联网查询，将秘密书架的书名或编号发送给 Bangumi':'自动联网查询，将书名或编号发送给 Bangumi';
 importDisclosure()
}
$('importAI').onchange=$('importOnline').onchange=importDisclosure;
$('importMode').onchange=()=>{
 if($('importSeries').value===activeWork()?.name)$('importSeries').value='';
 if($('importMode').value===mode)$('importSeries').setAttribute('list','workNames');else $('importSeries').removeAttribute('list');
 updateImportQuery()
};
function aiState(message,error=false){
 $('aiState').textContent=message;$('aiState').dataset.error=String(error)
}
function aiHost(){return $('aiHost').value.trim().toLowerCase()||'127.0.0.1'}
function lanAddress(){
 const host=aiHost();
 return ['127.0.0.1','localhost','::1'].includes(host)?'':'http://'+(host.includes(':')?'['+host+']':host)+':'+aiPort()+'/v1'
}
let installedModels=[],listTimer;
function scheduleModels(delay=0){
 clearTimeout(listTimer);
 if($('aiSource').value!=='local'||lanAddress())return;
 const rev=visionRev;
 listTimer=setTimeout(()=>{
  if(rev===visionRev&&$('lookupBox').open&&$('aiSource').value==='local')readModelList()
 },delay)
}
function managedLocal(){
 const id=$('aiModel').value.trim();
 return $('aiSource').value==='local'&&['localhost','127.0.0.1'].includes(aiHost())&&aiPort()===1234&&!!id&&
   (installedModels.some(m=>m.id===id||m.modelKey===id)||(savedAI.managed&&savedAI.model===id))
}
function showUnload(){
 const preset=managedLocal();
 $('localUnload').hidden=!preset;
 $('unloadSeconds').disabled=!$('autoUnload').checked;
 $('manualAI').disabled=$('aiSfw').disabled=$('aiNsfw').disabled=!$('useVision').checked||!$('aiModel').value.trim();
 $('unloadHint').textContent=!$('autoUnload').checked?'下次加载时墨架不设卸载计时。已加载的模型保留原设置。':
   '仅对墨架下次加载的本机模型生效。'+($('unloadSeconds').value==='0'?'每本书识别后释放内存，下一本需重新加载。':'释放内存，保留模型文件。')
}
$('autoUnload').onchange=$('unloadSeconds').onchange=showUnload;
function aiSummary(){
 showUnload();
 const provider=$('aiSource').value,local=provider==='local',ready=$('useVision').checked&&$('aiModel').value.trim();
 const url=aiBases[provider]||$('aiBase').value.trim().replace(/\/+$/,'');
 const saved=provider===savedAI.provider&&url===savedAI.base&&savedAI.keySaved;
 $('aiKey').placeholder=saved?'已存入系统凭据存储，留空沿用':'填写该服务的 API 密钥';
 $('aiNotice').textContent=managedLocal()?($('useVision').checked?'查不到书名时自动加载所选模型。已加载则直接复用。':'已选本机模型。勾选上方「启用」并保存后，查不到书名时才会自动加载。'):local&&lanAddress()?'局域网使用未加密 HTTP。请仅连接可信设备。识图时，普通书架会自动发第一页到 '+lanAddress()+'，秘密书架每次确认。':local?'查不到或联网失败时交给本机模型识别第一页。请使用可信且不向云端转发的模型。':'识图时，普通书架会自动上传第一页，秘密书架每次单独确认。接收方为 '+(url||'你填写的服务')+'，可能产生费用。';
 aiState($('useVision').checked&&!ready?'模型标识为空，保存后将跳过 AI。':ready?'已选择'+aiNames[provider]+'。联网有匹配时不会自动识图。':'仅联网查询。关闭开关或清空模型标识即可跳过 AI。')
}
function chooseProvider(){
 const provider=$('aiSource').value,local=provider==='local',same=provider===savedAI.provider;
 visionRev++;$('visionLocal').hidden=!local;$('visionCloud').hidden=local;
 $('baseLine').hidden=provider!=='custom';$('listVision').disabled=false;$('listVision').textContent='刷新列表';
 $('aiKey').value='';$('forgetAI').checked=false;$('aiKey').disabled=false;
 $('aiBase').value=same&&provider==='custom'?savedAI.base:'';
 $('aiModel').value=same?savedAI.model:({openai:'gpt-5.4-mini',deepseek:'deepseek-flash'})[provider]||'';
 $('useVision').checked=same&&savedAI.enabled;
 $('visionModels').hidden=true;$('visionModels').replaceChildren();aiSummary();scheduleModels()
}
$('aiSource').onchange=chooseProvider;
$('aiBase').oninput=()=>{$('aiKey').value='';$('forgetAI').checked=false;$('aiKey').disabled=false;aiSummary()};
$('forgetAI').onchange=()=>{
 $('aiKey').disabled=$('forgetAI').checked;
 if($('forgetAI').checked){$('aiKey').value='';$('useVision').checked=false}
 aiSummary()
};
async function lookupSettings(){
 const seq=++visionRev,from=$('describeBox').open?$('describeBox'):$('preferenceBox');
 const opts=await api('vision-settings');
 if(seq!==visionRev||!from.open)return;
 $('manualAI').checked=!!opts.manualAI;
 $('autoUnload').checked=opts.autoUnload!==false;$('unloadSeconds').value=String(opts.unloadSeconds??180);
 installedModels=[];savedAI=opts;$('aiSfw').checked=!!opts.aiSfw;$('aiNsfw').checked=!!opts.aiNsfw;$('autoSfw').checked=opts.autoSfw;$('autoNsfw').checked=opts.autoNsfw;
 $('aiHost').value=opts.host||'127.0.0.1';$('aiPort').value=opts.port;$('aiSource').value=opts.provider;chooseProvider();
 $('aiGuide').hidden=true;$('aiExplain').setAttribute('aria-expanded','false');
 modal('lookupBox');$('lookupBox').scrollTop=0
}
$('openLookup').onclick=lookupSettings;
$('lookupBox').onclose=()=>{clearTimeout(listTimer);visionRev++;$('aiKey').value='';$('aiModel').value='';$('visionModels').replaceChildren()};
$('aiExplain').onclick=()=>{$('aiGuide').hidden=!$('aiGuide').hidden;$('aiExplain').setAttribute('aria-expanded',String(!$('aiGuide').hidden))};
$('aiHost').oninput=$('aiPort').oninput=()=>{
 visionRev++;$('listVision').disabled=false;$('listVision').textContent='刷新列表';$('visionModels').hidden=true;$('visionModels').replaceChildren();
 $('aiModel').value='';$('useVision').checked=false;aiSummary()
};
$('aiHost').onchange=$('aiPort').onchange=()=>scheduleModels(350);
$('useVision').onchange=aiSummary;
$('aiModel').oninput=()=>{if(!$('visionModels').hidden)$('visionModels').value=$('aiModel').value.trim();aiSummary()};
$('visionModels').onchange=()=>{
 if(!$('visionModels').value)return;
 $('aiModel').value=$('visionModels').value;aiSummary()
};
function aiPort(){return $('aiPort').value===''?1234:Number($('aiPort').value)}
$('listVision').onclick=()=>readModelList();
async function readModelList(){
 clearTimeout(listTimer);
 if(!$('lookupBox').open||$('aiSource').value!=='local')return;
 const seq=++visionRev;
 $('listVision').disabled=true;$('listVision').textContent='刷新中…';aiState('正在刷新列表，不加载模型…');
 try{
  const {models,installed=[]}=await api('vision-models',{port:aiPort(),host:aiHost()});
  if(seq!==visionRev||!$('lookupBox').open)return;
  installedModels=installed;
  if(!models.length&&!installed.length){
   $('visionModels').hidden=true;aiSummary();return aiState('未找到可用模型。请确认已下载支持图片的模型，或检查服务地址后刷新。',true)
  }
  const list=$('visionModels');
  const pretty=m=>(m.loaded?'已加载':'已安装')+' · '+(m.size/1e9).toFixed(1)+' GB · '+m.name;
  list.replaceChildren(new Option('选择视觉模型',''),...installed.map(m=>new Option(pretty(m),m.id)),...models.map(m=>new Option('服务提供 · '+m,m)));
  const id=$('aiModel').value.trim();
  list.value=installed.find(m=>m.modelKey===id)?.id||id;
  if(list.selectedIndex<0)list.value='';
  list.hidden=false;aiSummary();
  aiState(installed.length?'本机已安装 '+installed.length+' 个视觉模型。刷新列表不会加载模型。':'读取到 '+models.length+' 个服务模型。请选择支持图片输入的模型。');

 }catch(e){if(seq===visionRev)aiState(e.message,true)}
 finally{if(seq===visionRev){$('listVision').disabled=false;$('listVision').textContent='刷新列表'}}
};
$('saveLookup').onclick=async()=>{
 const model=$('aiModel').value.trim(),provider=$('aiSource').value,cloud=provider!=='local',forget=cloud&&$('forgetAI').checked;
 const enabled=$('useVision').checked&&!!model&&!forget;
 const data={enabled,provider,model,manualAI:$('manualAI').checked,aiSfw:$('aiSfw').checked,aiNsfw:$('aiNsfw').checked,host:cloud?savedAI.host:aiHost(),port:cloud?savedAI.port:aiPort(),autoSfw:$('autoSfw').checked,autoNsfw:$('autoNsfw').checked};
 if(!$('localUnload').hidden){
  data.managed=true;data.autoUnload=$('autoUnload').checked;data.unloadSeconds=+$('unloadSeconds').value
 }
 if(!cloud&&enabled&&lanAddress()&&(!savedAI.enabled||savedAI.base!==lanAddress())&&
    !confirm('启用局域网模型 '+lanAddress()+'？使用未加密 HTTP。联网查询无结果或失败时，普通书架自动发送第一页，秘密书架每次单独确认。'))return;
 if(cloud){
  data.base=aiBases[provider]||$('aiBase').value.trim();data.apiKey=$('aiKey').value.trim();data.forget=forget;
  if(!data.base&&(enabled||forget||data.apiKey))return aiState('请先填入服务的 HTTPS 基础地址。',true);
  if(forget&&!confirm('从系统凭据存储删除 '+data.base+' 的 API 密钥并停用识图？'))return;
  if(enabled&&(!savedAI.enabled||provider!==savedAI.provider||data.base!==savedAI.base||model!==savedAI.model)&&
     !confirm('启用 '+data.base+' 的 '+model+'？\n联网查询无结果或失败时，普通书架会自动发送第一页。秘密书架每次发送前都要确认。服务商可能计费。'))return
 }
 if((cloud||!model)&&(!Number.isInteger(data.port)||data.port<1024||data.port>65535))data.port=1234;
 $('saveLookup').disabled=true;
 try{
  const conf=await api('vision-settings',data);
  savedAI=conf;autoAI={sfw:conf.aiSfw,nsfw:conf.aiNsfw};autoQueries={sfw:conf.autoSfw,nsfw:conf.autoNsfw};showLookupState(conf.enabled,conf.provider,conf.base);
  $('lookupBox').close();notify(conf.enabled?'已保存，查不到再用'+aiNames[conf.provider]:'已保存，仅联网查询')
 }catch(e){aiState(e.message,true)}
 finally{$('saveLookup').disabled=false}
};
let catalogueRev=0,activeLookup=null;
const importedResults=new Map(),queuedImports={sfw:new Map(),nsfw:new Map()};
let lookupQueue=Promise.resolve();
function discardLookups(){
 catalogueRev++;activeLookup=null;importedResults.clear();lookupQueue=Promise.resolve();
 for(const id of ['metaName','metaAuthor','metaSummary','metadataQuery'])$(id).value='';
 $('metaCover').replaceChildren();$('metadataMatches').replaceChildren();$('metadataStatus').textContent=''
}
function showLookupResult(w){
 const button=$('lookupWork');
 button.hidden=!importedResults.has(w.cover.id);
 button.textContent=button.hidden?'':lookupLabel(w)
}
function lookupLabel(w){
 const result=importedResults.get(w.cover.id);
 return !result?'联网查资料':result.pending?'查询中…':result.items?.length?'核对资料':result.failed?(result.settings?'AI 查验失败 · 查看':'查询失败 · 查看'):'未查到 · 查看'
}
async function queryTitles(b,query,valid,progress,localOnly=false,policy=activeAI){
 let reason='未查到匹配作品。',failed=false,foreign=[];
 if(!localOnly){
  progress('正在联网查询 Bangumi…');
  try{
   const {items}=await api('catalogue',{query,private:!!b.private});
   if(!valid())return;
   if(items.length&&items.every(x=>x.untranslated)){
    foreign=items;reason='只找到外文原名，暂无中文译名。'
   }else if(items.length)return {items:items.sort((a,b)=>Number(!!a.untranslated)-Number(!!b.untranslated)),network:true,message:'找到 '+items.length+' 条候选资料。点击填入，核对后再保存。'}
  }catch(e){reason='联网查询失败，请检查网络或稍后重试。';failed=true}
 }else reason=policy.online===false?'本次仅用 AI。':'联网结果不匹配。';
 if(!valid())return;
 if(b.demo||policy.ai===false)return {items:foreign,network:!!foreign.length,failed,message:reason+(policy.ai===false?' 本次未选择 AI，保留原书名。':'')};
 let conf;
 try{conf=await api('vision-settings')}catch(e){return {items:[],failed:true,message:reason+' 无法读取检索设置。',settings:true}}
 if(!valid())return;
 if(!localOnly&&policy.ai===undefined&&conf.manualAI!==true)return {items:foreign,network:!!foreign.length,failed,message:reason+' 手动查询只查文字。'};
 if(!conf.enabled||!conf.model)return {items:foreign,network:!!foreign.length,failed,message:reason+' AI 未启用，已跳过。原书名已保留。'};
 const cloud=!!conf.base,name=conf.provider==='local'&&cloud?'局域网 AI':aiNames[conf.provider];
 if((cloud||policy.ai===true)&&(!policy.enabled||policy.provider!==conf.provider||policy.base!==conf.base))
  return {items:[],message:reason+' 识图服务已变更，本次没有上传。请重新查询。'};
 let grant;
 try{
  const params={unmatched:true,fallback:true};
  if(cloud){
   params.target={provider:conf.provider,base:conf.base,model:conf.model};
   if(b.private){
    const ok=confirm('秘密书架 · 仅本次\n允许将《'+b.title+'》的第一页以图片发送到 '+conf.base+'（'+conf.model+'）识别书名吗？\n'+(conf.provider==='local'?'局域网使用未加密 HTTP。':'服务商可能保存图片或收取费用。')+'取消将保留原名。');
    if(!ok)return {items:foreign,network:!!foreign.length,message:reason+' 已取消，本次没有上传图片，原名已保留。'}
   }
  }
  if(!valid())return;
  progress(reason+(conf.managed?' 正在准备本机模型并查验第一页，首次加载需要一些时间…':' 正在用'+name+'查验第一页…'));
  if(b.private&&!tokens[b.id])grant=await api('unlock/'+b.id,{});
  if(!valid())return;
  const uri=b.id+(b.private?'?token='+(grant?.token||tokens[b.id]):'');
  if(cloud&&b.private){
   params.consent=(await api('vision-consent/'+uri,{target:params.target})).ticket;
   if(!valid())return
  }
  const item=await api('first-title/'+uri,params);
  if(!valid())return;
  return {items:[item,...foreign],message:reason+' '+name+' 提供了简体中文书名建议，请对照原题核实。'+(item.warning||'')}
 }catch(e){
  return {items:foreign,network:!!foreign.length,failed:true,settings:true,message:reason+'\n'+name+' 查验失败，原书名已保留。'+e.message}
 }finally{
  if(grant)api('lock',{[b.id]:grant.token}).catch(()=>{})
 }
}
function enqueueImports(ids,target,policy=activeAI){
 for(const id of ids)queuedImports[target].set(id,policy);
 processImports()
}
function processImports(){
 const pending=queuedImports[mode];
 if(!pending.size)return;
 const generation=rev;
 for(const w of workList){
  const ids=w.books.filter(b=>pending.has(b.id)).map(b=>b.id);
  if(!ids.length||w.demo)continue;
  const policy=pending.get(ids[0]);
  for(const id of ids)pending.delete(id);
  const b=w.books.find(x=>x.id===ids[0]),key=w.cover.id,query=w.name.trim().slice(0,80);
  if(!query)continue;
  const record={pending:true,query,message:policy.online===false?'等待 AI 识别…':'等待联网查询…'};
  importedResults.set(key,record);
  if(activeWork()?.cover.id===key)showLookupResult(w);
  const valid=()=>generation===rev&&importedResults.get(key)===record&&workList.some(x=>x.cover.id===key&&x.name===w.name);
  const update=()=>{
   if(!valid())return;
   if(activeLookup===record&&$('describeBox').open)presentLookup(record,catalogueRev);
   if(activeWork()?.cover.id===key)showLookupResult(w)
  };
  lookupQueue=lookupQueue.then(async()=>{
   if(!valid())return;
   const response=await queryTitles(b,query,valid,message=>{record.message=message;update()},policy.online===false,policy);
   if(!valid()||!response)return;
   Object.assign(record,response,{pending:false});update();
   if(!workId&&!document.querySelector('dialog[open]'))drawWorks();
   if(record.failed&&!document.querySelector('dialog[open]'))notify(record.message)
  }).catch(()=>{if(valid()){record.pending=false;record.failed=true;record.items=[];record.message='查询失败，原书名已保留。';update()}})
 }
}
function resetLookup(){
 catalogueRev++;activeLookup=null;$('metadataMatches').replaceChildren();$('metadataStatus').textContent='';$('lookup').disabled=false
}
$('describeBox').addEventListener('close',()=>{
 resetLookup();
 for(const id of ['metaName','metaAuthor','metaSummary','metadataQuery'])$(id).value='';
 $('metaCover').replaceChildren()
});
$('metaCover').onchange=resetLookup;
$('metadataQuery').oninput=resetLookup;
$('metadataQuery').onkeydown=e=>{if(e.key==='Enter'&&!e.isComposing){e.preventDefault();$('lookup').click()}};
function presentLookup(record,seq){
 if(seq!==catalogueRev||!$('describeBox').open)return;
 const results=$('metadataMatches');
 results.replaceChildren();results.scrollTop=0;$('metadataStatus').textContent=record.message;$('metadataStatus').dataset.error=String(!!record.failed);
 $('lookup').disabled=!!record.pending;
 if(record.pending)return;
 for(const item of record.items||[]){
  const btn=node('button','metadataMatch');
  const detail=item.untranslated?'外文原名 · 暂无中文译名':record.network?[item.original!==item.name?item.original:'',item.author,item.year].filter(Boolean).join(' · '):'原题　'+item.original;
  btn.append(node('b','',item.name),node('small','',detail));
  if(item.summary)btn.append(node('span','',item.summary.slice(0,74)));
  btn.onclick=()=>{
   if(seq!==catalogueRev||!$('describeBox').open)return;
   $('metaName').value=item.name;
   if((record.network||item.untranslated)&&item.author)$('metaAuthor').value=item.author;
   if((record.network||item.untranslated)&&item.summary)$('metaSummary').value=item.summary;
   $('metadataSearch').open=false;notify(record.network||item.untranslated?'已填入可用资料，请核对后保存':'只填入了书名，请核对后保存')
  };
  results.append(btn)
 }
 if((record.network||record.message?.includes('手动查询只查文字'))&&!activeWork()?.demo){
  api('vision-settings').then(conf=>{
   if(seq!==catalogueRev||!$('describeBox').open||!conf.enabled||!conf.model)return;
   const alt=node('button','text','都不匹配，用'+aiNames[conf.provider]+'查验第一页');
   alt.onclick=()=>runLookup(true);results.append(alt)
  }).catch(()=>{})
 }
 if(!record.items?.length){
  const retry=node('button','text','重新联网查询');retry.onclick=()=>runLookup();results.append(retry);
  if(record.settings){const settings=node('button','text','检查设置');settings.onclick=lookupSettings;results.append(settings)}
 }
}
async function runLookup(localOnly=false){
 const w=activeWork(),b=w?.books.find(x=>x.id===$('metaCover').value),query=$('metadataQuery').value.trim();
 if(!b||!$('describeBox').open)return;
 if(!query)return notify('请先填写书名或编号。');
 resetLookup();
 const seq=catalogueRev,valid=()=>seq===catalogueRev&&$('describeBox').open&&$('metaCover').value===b.id;
 $('lookup').disabled=true;$('metadataStatus').dataset.error='false';
 try{
  const result=await queryTitles(b,query,valid,message=>{if(valid())$('metadataStatus').textContent=message},localOnly);
  if(valid()&&result)presentLookup(result,seq)
 }finally{if(valid())$('lookup').disabled=false}
}
$('lookup').onclick=()=>runLookup();
$('lookupWork').onclick=()=>{
 const w=activeWork();if(!w)return;
 $('describe').click();$('metadataSearch').open=true;
 const record=importedResults.get(w.cover.id);
 if(record){activeLookup=record;$('metadataQuery').value=record.query;presentLookup(record,catalogueRev)}
};

let printJob=null;
const printItem=()=>printJob?.files[printJob.index];
const printLength=f=>f.end-f.start+1;
const printValid=j=>j===printJob&&$('printBox').open;
function printReady(j){
 $('printConfirm').disabled=!j.done||!j.ready||!!j.error||j.saving;
 $('printStatus').textContent=j.error||(!j.done?'正在按章节检测拼页，未确认前不会制作或发送。':j.send?'发送至 '+j.recipient+' · '+j.files.length+' 个章节'+(j.private?' · 邮箱和 Kindle 会保留可读副本':''):'共 '+j.files.length+' 个章节 · 未手动拼合的待核对页保持分开。')
}
function selectView(view){
 const j=printJob;if(!j?.page)return;
 const p=j.page,area=$('printImages');
 if(view==='seam'&&!p.seam)view='after';
 j.view=view;area.replaceChildren();area.className='';area.scrollTop=area.scrollLeft=0;
 for(const btn of $('printTabs').children){
  btn.disabled=btn.dataset.view==='seam'&&!p.seam;
  btn.setAttribute('aria-pressed',String(view===btn.dataset.view))
 }
 $('printZoom').hidden=view==='seam'||view==='both';$('printZoom').textContent='放大';
 if(view==='seam'){
  const canvas=node('canvas'),im=p.after;
  canvas.width=Math.min(im.naturalWidth,560);canvas.height=im.naturalHeight;
  const x=Math.max(0,Math.min(im.naturalWidth-canvas.width,Math.round(im.naturalWidth*p.seam-canvas.width/2)));
  canvas.getContext('2d').drawImage(im,-x,0);canvas.setAttribute('aria-label','成品接缝局部，上下滚动查看');
  area.className='seamView';area.append(canvas);return
 }
 for(const key of view==='both'?['before','after']:[view]){
  const fig=node('figure');fig.append(p[key]);
  if(view==='both')fig.append(node('figcaption','',key==='before'?'原稿':'成品'));
  area.append(fig)
 }
}
$('printTabs').onclick=e=>{if(e.target.dataset.view)selectView(e.target.dataset.view)};
$('printZoom').onclick=()=>{
 const area=$('printImages'),on=area.classList.toggle('expanded');
 $('printZoom').textContent=on?'适应窗口':'放大';
 area.scrollLeft=(area.scrollWidth-area.clientWidth)/2;area.scrollTop=0
};
function printData(j,f,n){
 const d=Object.fromEntries(new FormData(j.form));
 d.pair=j.form.elements.pair.value;d.quality=+d.quality;if(j.send)d.target='mail';
 return {...d,start:f.start,end:f.end,page:n,single:false,marks:j.pairable?f.marks:{},previewToken:j.token}
}
async function printRequest(j,action,f,n,piece=0){
 if(f.b.private&&!tokens[f.b.id]){
  j.grants??=new Map();
  if(!j.grants.has(f.b.id))j.grants.set(f.b.id,auth(f.b).finally(()=>j.grants.delete(f.b.id)));
  await j.grants.get(f.b.id)
 }
 if(!printValid(j))throw Error('已取消');
 return api(link('preview/'+action+'/'+f.b.id,f.b.id),{...printData(j,f,n),piece})
}
function printWait(j,message,error=false){
 j.ready=false;j.page=null;
 $('printWaiting').textContent=message;$('printWaiting').classList.toggle('loading',!error);
 $('printRetry').hidden=!error;$('printZoom').hidden=true;$('printImages').replaceChildren();
 $('printTools').hidden=true;$('printResolution').textContent=$('printDetail').textContent='';
 $('printNext').disabled=$('printPrev').disabled=true;
 for(const button of $('printTabs').children)button.disabled=true;
 printReady(j)
}
function drawIndex(j){
 let joins=0,weak=0,marked=0;
 const buttons=[];
 for(const [index,f] of j.files.entries()){
  for(const [page,decision] of Object.entries(f.marks))if(decision==='single'&&j.pairable)marked++;
  for(const r of f.rows){
   if(r.kind==='review')weak++;else joins++;
   const btn=node('button',r.kind);
   const page=(j.files.length>1?numberLabel(index)+' · ':'')+r.page+'–'+(r.page+1);
   btn.append(node('b','',page),node('span','',({review:'待核对 · 分开',auto:'自动拼合',manual:'手动拼合',forced:'逐对拼合'})[r.kind]),node('small','spacer','查看 ›'));
   btn.title=r.note;btn.setAttribute('aria-current',String(index===j.index&&r.page===j.n));
   btn.onclick=()=>gotoPrint(index,r.page,0,r.kind==='review'?'both':'seam');
   buttons.push(btn)
  }
 }
 const area=$('pairIndex'),y=area.scrollTop;area.replaceChildren(...buttons);area.scrollTop=y;
 const through=j.files.reduce((n,f)=>n+f.checked,0);
 $('scanMeter').value=through;
 $('scanSummary').textContent=!j.pairable?'条漫和跨页拆分按单页处理。':
  (j.done?'已检测 '+through+' 页':'检测中 '+through+'/'+j.total)+' · 拼合 '+joins+' 处 · 待核对 '+weak+' 处'+(marked?' · 单页标记 '+marked:'');
 $('resetPairs').disabled=!j.pairable||!j.files.some(f=>Object.keys(f.marks).length);
 printReady(j)
}
function gotoPrint(index,n,piece=0,view){
 const j=printJob;if(!j||j.saving)return;
 j.index=index;const f=printItem(),len=printLength(f);
 j.n=Math.max(1,Math.min(len,Math.floor(n)||1));j.piece=piece;
 if(view)j.view=view;
 $('printChapter').value=index;$('printPage').max=len;$('printPage').value=j.n;
 $('printCount').textContent='/ '+len;
 const seq=++j.seq;
 if(j.n>f.checked){
  j.waiting=true;printWait(j,'正在检测这一页之前的拼合顺序…');return
 }
 j.waiting=false;
 if(f.rows.some(r=>r.page===j.n-1&&r.kind!=='review'))j.n--;
 $('printPage').value=j.n;
 printWait(j,j.form.elements.edition.value==='C'?'正在灰度排版…':'正在去网纹、超分并应用制作设置…');
 drawIndex(j);
 const valid=()=>printValid(j)&&seq===j.seq;
 (async()=>{
  const r=await printRequest(j,'render',f,j.n,piece);
  if(!valid())return;
  await Promise.all(['before','after'].map(async key=>{
   const im=new Image();im.alt=key==='before'?'原稿':'成品';im.src='data:image/jpeg;base64,'+r[key];r[key]=im;await im.decode()
  }));
  if(!valid())return;
  j.page=r;j.ready=true;j.piece=r.piece;
  $('printWaiting').classList.remove('loading');$('printWaiting').textContent='';
  $('printResolution').textContent=r.size.join(' × ')+(r.hit?' · 已复用':'');
  $('printCount').textContent='/ '+len+(r.count>1?' · 分段 '+(r.piece+1)+'/'+r.count:'');
  $('printPrev').disabled=!index&&j.n===1&&!r.piece;
  $('printNext').disabled=index===j.files.length-1&&r.through===len&&r.piece===r.count-1;
  $('printTools').hidden=!j.pairable;
  const candidate=f.rows.find(x=>x.page===j.n);
  $('printDetail').textContent=r.note+(candidate?.kind==='review'?' · '+candidate.note:'');
  $('printDetail').title=r.treatment;
  for(const btn of $('printTools').children){
   const m=btn.dataset.decision;
   btn.disabled=m==='join'&&j.n>=len;
   btn.setAttribute('aria-pressed',String(f.marks[j.n]===m));
   if(m==='single')btn.textContent=r.through!==j.n?'本页单独排版':'保留单页';
   if(m==='auto')btn.disabled=!f.marks[j.n]
  }
  selectView(j.view);printReady(j)
 })().catch(e=>{if(valid())printWait(j,e.message,true)})
}
function nextPrint(step){
 const j=printJob;if(!j?.ready||j.saving)return;
 const {count,piece,through}=j.page;
 if(step>0){
  if(piece+1<count)return gotoPrint(j.index,j.n,piece+1);
  if(through<printLength(printItem()))return gotoPrint(j.index,through+1);
  if(j.index+1<j.files.length)gotoPrint(j.index+1,1)
 }else{
  if(piece>0)return gotoPrint(j.index,j.n,piece-1);
  if(j.n>1)return gotoPrint(j.index,j.n-1,-1);
  if(j.index>0)gotoPrint(j.index-1,printLength(j.files[j.index-1]),-1)
 }
}
$('printPrev').onclick=()=>nextPrint(-1);$('printNext').onclick=()=>nextPrint(1);
$('printPage').onchange=e=>gotoPrint(printJob.index,+e.target.value);
$('printPage').onkeydown=e=>{if(e.key==='Enter'){e.preventDefault();e.target.blur()}};
$('printChapter').onchange=e=>gotoPrint(+e.target.value,1);
$('printBox').onkeydown=e=>{
 if(!['INPUT','SELECT'].includes(e.target.tagName)&&['ArrowLeft','ArrowRight'].includes(e.key)){
  e.preventDefault();e.stopPropagation();nextPrint(e.key==='ArrowLeft'?-1:1)
 }
};
function rescan(j){
 const round=++j.round,valid=()=>printValid(j)&&round===j.round;
 j.done=false;j.error='';j.pairable=j.form.elements.mode.value!=='strip'&&j.form.elements.layout.value!=='split';
 j.form.elements.pair.disabled=!j.pairable;
 for(const f of j.files){f.rows=[];f.checked=0}
 j.waiting=true;j.seq++;printWait(j,'正在检测相邻页和接缝…');drawIndex(j);
 (async()=>{
  for(const f of [printItem(),...j.files.filter(item=>item!==printItem())]){
   const len=printLength(f);
   if(!j.pairable||(j.form.elements.pair.value==='off'&&!Object.keys(f.marks).length))f.checked=len;
   while(f.checked<len){
    if(!valid())return;
    const r=await printRequest(j,'scan',f,f.checked+1);
    if(!valid())return;
    if(!(r.next>f.checked+1))throw Error('拼页检测未完成，请重试。');
    f.rows.push(...r.rows);f.checked=r.next-1;
    if(j.waiting&&printItem().checked>=j.n)gotoPrint(j.index,j.n,j.piece);
    drawIndex(j)
   }
   if(j.waiting&&printItem().checked>=j.n)gotoPrint(j.index,j.n,j.piece)
  }
  if(valid()){j.done=true;drawIndex(j)}
 })().catch(e=>{if(valid()){j.error=e.message;j.seq++;printWait(j,e.message,true)}})
}
$('printRetry').onclick=()=>{if(printJob?.token)rescan(printJob)};
$('printTools').onclick=e=>{
 const j=printJob,m=e.target.dataset.decision;if(!m||!j?.ready||j.saving)return;
 const {n}=j,f=printItem();
 if(m==='auto')delete f.marks[n];
 else{
  if(m==='join'&&f.marks[n+1]){
   if(!confirm('下一页已有手动标记，确定将它和本页拼在一起？'))return;
   delete f.marks[n+1]
  }
  f.marks[n]=m
 }
 j.piece=0;j.view=m==='join'?'seam':'after';rescan(j)
};
$('resetPairs').onclick=()=>{
 const j=printJob;if(!j||j.saving||!confirm('清除此批次的所有手动拼页标记？'))return;
 j.files.forEach(f=>f.marks={});rescan(j)
};
function syncPrintForm(src,dest){
 for(const control of src.elements){
  if(!control.name)continue;
  const target=dest.elements.namedItem(control.name);
  if(control.type==='checkbox')target.checked=control.checked;else target.value=control.value
 }
}
$('printOptions').onchange=e=>{
 const j=printJob;if(!j||!j.token||j.saving)return;
 if(['mode','pair','layout','edition'].includes(e.target.name))rescan(j);
 else gotoPrint(j.index,j.n,j.piece)
};
$('printOptions').onsubmit=e=>e.preventDefault();
async function openPrint(){
 if(printJob||!pendingCollection)return;
 const plan=pendingCollection;
 if(!$('collectionTitle').value.trim())return notify('请填写书名');
 const files=plan.list,form=$('printOptions'),source=makeForm;
 form.replaceChildren(...Array.from(source.children).map(x=>x.cloneNode(true)));syncPrintForm(source,form);
 const j={files,form,source,send:!!plan?.send,recipient:plan?.recipient,private:!!files[0].b.private,index:0,n:1,piece:0,view:'after',seq:0,round:0,total:files.reduce((s,f)=>s+printLength(f),0)};
 printJob=j;
 $('printChapter').replaceChildren(...files.map((f,i)=>new Option(numberLabel(i)+'　'+f.label,i)));
 $('printChapter').disabled=files.length===1;$('printPage').value=1;$('printPage').max=printLength(files[0]);
 $('printCount').textContent='/ '+printLength(files[0]);$('scanMeter').max=j.total;
 $('printConfirm').textContent=j.send?'确认制作并发送':'确认并制作全部';
 $('printSide').scrollTop=0;
 modal('printBox');printWait(j,'准备检测…');
 try{
  const {token}=await api('preview/open',{});
  if(!printValid(j)){await api('preview/close',{previewToken:token});return}
  j.token=token;rescan(j)
 }catch(e){if(printValid(j)){printWait(j,e.message,true);$('printRetry').hidden=true}}
}
$('printBox').oncancel=e=>{if(printJob?.saving)e.preventDefault()};
$('printBox').onclose=()=>{
 const j=printJob;if(!j)return;
 printJob=null;
 if(j.token&&!j.committed)api('preview/close',{previewToken:j.token}).catch(()=>{});
 $('printImages').replaceChildren();$('printChapter').replaceChildren();$('pairIndex').replaceChildren();$('printOptions').replaceChildren();
 $('printStatus').textContent=$('scanSummary').textContent=$('printDetail').textContent='';
 $('printPage').value='';$('printWaiting').textContent=''
};
$('printConfirm').onclick=async()=>{
 const j=printJob;
 if(!j||!j.ready||!j.done||j.saving||j.error)return;
 j.saving=true;printReady(j);
 $('printBack').disabled=$('exitPrint').disabled=true;
 try{
  syncPrintForm(j.form,j.source);
  const ok=await commitCollection(j.token,j.pairable);
  if(ok&&printValid(j)){j.committed=true;$('printBox').close()}
 }catch(e){if(printValid(j))notify(e.message)}
 finally{
  $('printBack').disabled=$('exitPrint').disabled=false;j.saving=false;
  if(printValid(j))printReady(j)
 }
};

function closeHistory(){
 $('recentPanel').hidden=true;
 $('recentBtn').setAttribute('aria-expanded','false');
 $('recentList').replaceChildren()
}
function drawHistory(){
 const recent=workList.filter(w=>w.stamp&&Boolean(w.private)===(mode==='nsfw')).sort((a,b)=>b.stamp-a.stamp);
 const list=$('recentList');
 list.replaceChildren();
 if(!recent.length){list.append(node('p','','还没有阅读记录'));return}
 for(const w of recent){
  const e=w.resume,b=e.b,online=canRead(w,e);
  const title=node('b','',w.name),meta=node('small','',[w.episodes.length>1?e.label:'',b.read?'第 '+b.read+' / '+b.pages+' 页':'',online?'':'离线'].filter(Boolean).join(' · '));
  const btn=node('button','recentItem');
  btn.title=online?'继续阅读 · '+w.name:'查看作品 · '+w.name;
  btn.append(title,meta,node('span','',online?'继续 ›':'目录 ›'));
  btn.onclick=()=>{
   closeHistory();
   if(!workList.includes(w))return;
   if(activeWork()!==w)enterWork(w.cover);
   if(online)return playEpisode(w,e)
  };
  list.append(btn)
 }
}
$('recentBtn').onclick=()=>{
 if(!$('recentPanel').hidden)return closeHistory();
 clearCovers();drawHistory();$('recentPanel').hidden=false;$('recentBtn').setAttribute('aria-expanded','true')
};
function outsideHistory(e){
 if(!$('recentPanel').hidden&&!$('historyWrap').contains(e.target))closeHistory()
}
document.addEventListener('pointerdown',outsideHistory);
document.addEventListener('focusin',outsideHistory);
window.addEventListener('blur',closeHistory);

const credentialHelp={
 qq:['QQ 邮箱授权码',[
 '在电脑浏览器打开 mail.qq.com，登录准备发信的 QQ 邮箱。',
 '打开「设置 → 账号与安全 → 安全设置」，找到 POP3 / IMAP / SMTP 服务。旧版页面可在「设置 → 账户」中查找。',
 '开启包含 SMTP 的服务。已开启时，找「生成授权码」。按页面提示完成扫码、短信或其他安全验证。',
 '复制生成的授权码，回到墨架，填入「QQ 邮箱授权码」。请用生成授权码的同一个邮箱发件。'
 ],'页面里找不到旧授权码时，可以为墨架单独生成一个。短信验证码只在 QQ 邮箱的验证流程中使用。'],
 gmail:['Google 应用专用密码',[
 '登录准备发信的 Google 账号，打开「安全性」并启用两步验证。',
 '在浏览器打开 myaccount.google.com/apppasswords，按提示再次验证身份。',
 '应用名称填写「墨架」，点「创建」。复制生成的 16 位应用专用密码。',
 '回到墨架，填写对应的 Gmail 地址并粘贴密码。分组空格会自动去除。'
 ],'看不到入口时，请检查两步验证、组织账号限制或高级保护设置。只允许 OAuth 登录的账号暂时无法使用。'],
 icloud:['Apple App 专用密码',[
 '确认已开通 iCloud 邮件，并为 Apple 账户开启双重认证。',
 '登录 account.apple.com，打开「登录与安全 → App 专用密码」。',
 '点「生成 App 专用密码」或加号，名称填「墨架」，按要求验证身份。',
 '将生成的密码连同短横线原样粘贴到墨架。发件邮箱填完整的 iCloud 邮件地址。'
 ],'请勿填写 Apple 账户的登录密码或设备验证码。修改账户密码后如发送失败，请重新生成 App 专用密码。'],
 custom:['SMTP 授权码或应用专用密码',[
 '在自己的邮箱官网查找「第三方客户端」「SMTP」或「应用专用密码」。公司或学校邮箱请先确认管理员允许 SMTP 发信。',
 '按服务商要求开通 SMTP，用「墨架」作为名称生成单独的客户端凭据。',
 '从官方文档取得发件服务器、加密方式和端口，核对服务器域名后填写。墨架用完整的发件邮箱地址登录。',
 '将专用凭据填回墨架。若服务商只支持网页登录、OAuth 或要求独立用户名，此方式不适用。'
 ],'只填你信任的服务商提供的 SMTP 域名。请勿尝试用网页登录密码代替专用凭据。']
};
for(const id of ['163','126'])credentialHelp[id]=['网易 '+id+' 客户端授权密码',[
 '在电脑浏览器打开 mail.'+id+'.com，登录要使用的发件邮箱。',
 '点网页上方「设置」，选择「POP3/SMTP/IMAP」或「客户端设置」。',
 '开启包含 SMTP 的服务，点「新增授权密码」或「新增授权码」。按页面提示完成手机安全验证。',
 '复制新生成的客户端授权密码，在墨架填写完整的 @'+id+'.com 发件地址，并粘贴该密码。'
 ],'授权密码和网页登录密码分开使用。忘记授权密码可重新生成，不必停用其他客户端。'];
const otherHelp={
 provider:['如何选择发件邮箱',[
 '选择你准备用来把 EPUB 发给 Kindle 的邮箱服务商。发件邮箱填完整地址，Kindle 地址填在下方的收件栏。',
 '使用自有域名或列表外的邮箱时，选择「自定义 SMTP」。先确认服务商支持加密 SMTP 和客户端专用密码。',
 '点授权码旁的问号查看该服务商的具体步骤。仅在本机阅读或制作 EPUB 可以跳过发送设置。'
 ],'目前一次使用一个发件账号。Outlook.com 等要求 OAuth 登录的邮箱暂不支持。'],
 smtp:['服务器和端口怎么填',[
 '在邮箱官网的客户端设置中查找 SMTP 发件服务器。只填写域名，不要加 https://、端口号或路径。',
 '按服务商文档选择 SSL / TLS（通常为 465）或 STARTTLS（通常为 587），两者不能随意互换。',
 '核对域名和端口。墨架会用完整的发件邮箱作为登录名，且只在加密连接成功后提交凭据。'
 ],'不要把收件服务器 IMAP 或 POP3 填在这里。连接失败时请核对服务商设置，不支持明文连接。'],
 kindle:['Kindle 地址和发件人白名单',[
 '登录 Kindle 设备使用的亚马逊账号，打开「管理我的内容和设备」或 Manage Your Content and Devices。',
 '进入「偏好设置 → 个人文档设置」(Preferences → Personal Document Settings)。',
 '在 Send to Kindle Email Settings 下，复制目标设备对应的 @kindle.com 地址，粘贴到墨架的「Kindle 收件地址」。',
 '回到同页的 Approved Personal Document Email List，选择添加地址，填写墨架里使用的完整发件邮箱并确认。'
 ],'更换发件邮箱后要重新检查白名单。保存设置不会发送邮件。发送后如收到亚马逊确认邮件，请先核对文件和发件人。']
};
let savedMail=null;
$('guideProvider').replaceChildren(...Array.from($('mailProvider').options).slice(1).map(o=>o.cloneNode(true)));
function renderMailHelp(topic){
 const secret=topic==='secret';
 $('guideChooser').hidden=!secret;
 const [title,steps,note]=secret?credentialHelp[$('guideProvider').value]:otherHelp[topic];
 $('guideTitle').textContent=title;
 $('guideSteps').replaceChildren(...steps.map(text=>node('li','',text)));
 $('guideNote').textContent=note;
 $('mailGuide').scrollTop=0
}
document.querySelectorAll('.mailHelp').forEach(b=>b.onclick=()=>{
 $('guideProvider').value=$('mailProvider').value||'qq';
 renderMailHelp(b.dataset.topic);modal('mailGuide')
});
$('guideProvider').onchange=()=>renderMailHelp('secret');
function mailFields(){
 const provider=$('mailProvider').value,custom=provider==='custom';
 $('customSMTP').hidden=!custom;
 $('credentialLabel').textContent=credentialHelp[provider]?.[0]||'授权码或应用专用密码';
 const same=savedMail?.sender&&savedMail.provider===provider&&savedMail.sender===$('mailFrom').value.trim()
  &&(!custom||(savedMail.host===$('smtpHost').value.trim().toLowerCase()&&savedMail.port===+$('smtpPort').value&&savedMail.security===$('smtpSecurity').value));
 $('mailKey').placeholder=same?'留空沿用已保存的凭据':'请勿填写邮箱登录密码';
 $('mailNote').textContent=savedMail?.sender&&!same?'更换账号或服务器需重新填写凭据。保存后旧凭据仍在本机系统凭据存储中。':'凭据保存在 系统凭据存储。保存时不验证登录，也不发邮件。'
}
$('mailProvider').onchange=()=>{$('mailKey').value='';mailFields()};
$('smtpSecurity').onchange=()=>{$('smtpPort').value=$('smtpSecurity').value==='ssl'?465:587;$('mailKey').value='';mailFields()};
for(const id of ['smtpHost','smtpPort','mailFrom'])$(id).oninput=()=>{$('mailKey').value='';mailFields()};
$('directSetup').onclick=$('openMail').onclick=$('setupForSend').onclick=async()=>{
 const owner=$('directBox').open?$('directBox'):$('locations').open?$('locations'):($('preferenceBox').open?$('preferenceBox'):$('collectionBox'));
 const data=await api('mail-settings');
 if(!owner.open)return;
 savedMail=data;
 $('mailProvider').value=data.provider||'';
 $('mailFrom').value=data.sender;
 $('mailTo').value=data.recipient;
 $('mailKey').value='';
 $('smtpHost').value=data.provider==='custom'?data.host:'';
 $('smtpSecurity').value=data.provider==='custom'?data.security:'ssl';
 $('smtpPort').value=data.provider==='custom'?data.port:465;
 $('mailClear').disabled=!data.sender;
 mailFields();modal('mailBox');$('mailBox').scrollTop=0
};
$('mailBox').onclose=()=>{
 savedMail=null;
 for(const id of ['mailKey','mailFrom','mailTo','smtpHost','mailProvider'])$(id).value='';
 if($('mailGuide').open)$('mailGuide').close()
};
async function saveMail(clear){
 if(clear&&!confirm('清除当前保存的收发地址和该账号在墨架中使用的凭据？'))return;
 const data=clear?{clear:true}:{provider:$('mailProvider').value,sender:$('mailFrom').value.trim(),recipient:$('mailTo').value.trim(),secret:$('mailKey').value.trim()};
 if(!clear&&!data.provider)return notify('请选择发件邮箱服务商。');
 if(data.provider==='custom'){
  data.host=$('smtpHost').value.trim();data.port=+$('smtpPort').value;data.security=$('smtpSecurity').value;
  if(!data.host||!Number.isInteger(data.port)||data.port<1||data.port>65535)return notify('请填写 SMTP 域名和有效端口。');
 }
 $('mailKey').value='';
 const plan=pendingCollection;
 $('mailSave').disabled=$('mailClear').disabled=true;
 try{
  await api('mail-settings',data);
  $('mailBox').close();
  if(plan?.send&&$('collectionBox').open)await updateRecipient(plan);
  if(directJob&&$('directBox').open)await loadDirect();
  notify(clear?'已清除发送设置':'设置已保存，未发送邮件')
 }finally{
  $('mailSave').disabled=false;
  $('mailClear').disabled=!savedMail?.sender
 }
}
$('mailSave').onclick=()=>saveMail(false);
$('mailClear').onclick=()=>saveMail(true);
