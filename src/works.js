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
  const last=items.reduce((a,b)=>a.stamp>=b.stamp?a:b);
  const groupedFiles=new Map();
  for(const file of items){
   if(!groupedFiles.has(file.variant))groupedFiles.set(file.variant,[]);
   groupedFiles.get(file.variant).push(file)
  }
  const episodes=[];
  for(const variants of groupedFiles.values()){
   const b=variants.slice().sort((a,b)=>Number(loc(b).online)-Number(loc(a).online)||b.stamp-a.stamp||Number(b.format==='EPUB')-Number(a.format==='EPUB'))[0];
   let label=b.title;
   if(b.title.startsWith(name)&&b.title.length>name.length)label=b.title.slice(name.length).replace(/^[\s·_\-]+/,'')||b.title;
   const toc=b.info.toc||[];
   if(toc.length>1)toc.forEach((entry,k)=>episodes.push({b,variants,start:entry.page,end:(toc[k+1]?.page||b.pages+1)-1,label:(items.length>1?label+' · ':'')+entry.title}));
   else episodes.push({b,variants,start:1,end:b.pages,label})
  }
  episodes.forEach((e,i)=>e.index=i);
  const resume=episodes.find(e=>e.b.id===last.id&&last.read>=e.start&&last.read<=e.end)||episodes[0];
  const volumes=new Set(items.map(x=>x.info.volume).filter(Boolean));
  const volumesOnly=volumes.size&&items.every(x=>x.format==='PDF'&&x.info.volume);
  const unit=volumesOnly&&items.length===episodes.length?'份':'话';
  const countText=volumesOnly?(volumes.size===1&&volumes.has('分段')?'1 册':volumes.size+' 卷')+' · '+items.length+' 份 PDF':episodes.length>1?'共 '+episodes.length+' 话':'单行本';
  return {name,cover,unit,countText,books:items,author,summary,episodes,resume,stamp:last.stamp,private:first.private,demo:first.demo}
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
function drawWorks(){
 if(!hoveredCover?.el.closest('#stageCover'))clearCovers();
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
  if(w.books.some(book=>book.exports.length)){
   const badge=node('span','madeBadge','已制作');badge.prepend(icon('check'));wrap.append(badge)
  }
  if(b.private){
   const toc=node('button','coverToc','目录 ›');toc.ariaLabel='查看目录 · '+w.name;toc.onclick=()=>enterWork(b);wrap.append(toc);
  }
  const title=node('span','bookname',w.name),hint=node('span','chapterCount',w.countText);
  const line=node('span','row');line.append(title,hint);
  let sub=w.stamp?'读至 '+(n>1?'第 '+(w.resume.index+1)+' '+w.unit+' · ':'')+'第 '+w.resume.b.read+' 页':w.demo?'墨架试读集':w.author||[...new Set(w.books.map(x=>x.format))].join(' / ')+' · '+w.episodes.reduce((sum,e)=>sum+e.end-e.start+1,0)+' 页';
  if(importedResults.has(b.id))sub=lookupLabel(w)+' · '+sub;
  info.append(line,node('small','',sub));info.title=w.name+' · 查看作品详情';info.onclick=()=>enterWork(b);
  card.append(wrap,info);row.append(card)
 }
}
function enterWork(b){
 closeHistory();clearCovers();
 chosenEpisodes.clear();$('workFiles').open=false;
 homeY=window.scrollY;workId=b.id;descending=false;
 const w=activeWork();batch=Math.floor(w.resume.index/50);
 $('home').hidden=true;$('workView').hidden=false;$('grid').replaceChildren();drawDetail(w);window.scrollTo(0,0)
}
function leaveWork(){
 chosenEpisodes.clear();
 conceal();workId=null;$('workView').hidden=true;$('home').hidden=false;
 $('workArt').replaceChildren();$('episodes').replaceChildren();draw();window.scrollTo(0,homeY)
}
function playEpisode(w,e,force=false){
 const inRange=e.b.read>=e.start&&e.b.read<=e.end;
 return readBook(e.b,'',force||!inRange?e.start:0,w)
}
function drawDetail(w){
 const b=w.cover,eps=w.episodes,N=eps.length;
 $('workTitle').textContent=$('crumb').textContent=w.name;
 if(hoveredCover?.el.closest('#workArt'))clearCovers();
 $('workArt').replaceChildren(artFor(b,w.name,true));
 $('author').textContent=w.author?'作者　'+w.author:'作者信息未填写';
 $('facts').replaceChildren(...[w.countText,eps.reduce((n,e)=>n+e.end-e.start+1,0)+' 页',[...new Set(w.books.map(x=>x.format))].join(' / '),w.private?'秘密书架':'普通书架'].map(t=>node('span','badge',t)));
 $('summary').textContent=w.summary;$('summary').hidden=!w.summary;
 const ep=w.resume;
 $('resume').textContent=(w.stamp?'继续阅读':'开始阅读')+(N>1?'　'+'第 '+(ep.index+1)+' '+w.unit:'')+(w.stamp?' · P'+ep.b.read:'');
 $('resume').onclick=()=>playEpisode(w,ep);$('resume').disabled=!loc(ep.b).online;
 $('append').hidden=!!w.demo;$('lookupWork').textContent=lookupLabel(w);
 $('countChapters').textContent=N+' '+w.unit;$('reverse').textContent=descending?'↓ 倒序':'↑ 正序';$('reverse').hidden=N<=1;
 $('batches').replaceChildren();batch=Math.min(batch,Math.floor((N-1)/50));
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
  const f=e.b,online=loc(f).online;
  const partLabel=f.info.part?(f.info.partName||('分段 '+f.info.part))+' · ':'';
  const sub=online?(f.read>=e.start&&f.read<=e.end?'读至 P'+f.read:f.read>e.end?'已读':(e.end-e.start+1)+' 页'):'已离线';
  info.append(node('b','',e.label),node('small','',partLabel+e.variants.map(v=>v.format).join(' / ')+' · '+sub+(busy(f)?' · '+f.status:f.exports.length?' · 已制作':'')));
  button.append(node('span','ordinal',numberLabel(e.index)),info);button.title=e.label;button.disabled=!online;
  button.onclick=()=>playEpisode(w,e);
  const menu=node('button','plain chapterMenu');menu.append(icon('more'));menu.title='编辑章节或制作 EPUB';menu.ariaLabel='章节操作 · '+e.label;
  menu.onclick=()=>chapterActions(f,e);
  const tick=node('label','epTick'),check=node('input');check.type='checkbox';check.ariaLabel='选择 '+numberLabel(e.index)+' '+e.label;
  check.checked=chosenEpisodes.has(episodeKey(e));check.onchange=()=>{
   if(check.checked)chosenEpisodes.add(episodeKey(e));else chosenEpisodes.delete(episodeKey(e));syncChoice(w)
  };
  tick.append(check);item.append(tick,button,menu);$('episodes').append(item)
 }
 syncChoice(w);workResults(w)
}
function chapterActions(f,e){
 const list=$('formats');list.replaceChildren();
 if(e.variants.length>1){
  list.append(node('p','','同一章节的不同版本，分别保留阅读进度。'));
  for(const v of e.variants){
   const line=node('div','row versionLine'),read=node('button','','阅读 '+v.format),detach=node('button','text spacer','拆成独立章节');
   read.disabled=!loc(v).online;
   read.onclick=()=>{$('actionsBox').close();readBook(v,'',v.read||Math.min(v.pages,e.start),activeWork())};
   detach.onclick=async()=>{await api('pair/'+v.id,{target:''});$('actionsBox').close();await refresh()};
   line.append(read,node('small','',v.pages+' 页 · '+size(v.bytes)),detach);list.append(line)
  }
 }
 const source=e.variants.find(v=>v.format!=='EPUB')||f;
 const other=books.filter(v=>!v.demo&&v.variant!==f.variant&&v.private===f.private&&(v.format==='EPUB')!==(f.format==='EPUB'));
 $('pairChoice').hidden=f.demo||!other.length||e.variants.length>1;
 $('pairTarget').replaceChildren(new Option('选择同一话的另一格式…',''),...other.map(v=>new Option([v.series,v.title,v.format,v.pages+' 页'].filter(Boolean).join(' · '),v.id)));
 $('pairTarget').onchange=async()=>{
   const target=$('pairTarget').value;if(!target)return;
   if(!confirm('将本文件作为所选章节的另一版本？两个原文件都会保留。'))return;
   await api('pair/'+f.id,{target});$('actionsBox').close();await refresh()
 };
 $('chapterName').textContent=f.title;$('makeChapter').hidden=false;$('makeChapter').disabled=!loc(f).online;
 const partial=e.start!==1||e.end!==f.pages||source.format==='EPUB';
 $('makeChapter').textContent=partial?'制作本话 EPUB':source.exports.length?'制作与查看 EPUB':'制作 EPUB';
 $('makeChapter').onclick=()=>{$('actionsBox').close();if(partial)prepareCollection([e],false);else openBook(source)};
 $('changeChapter').onclick=()=>{$('actionsBox').close();editBook(f)};
 modal('actionsBox')
}
$('homeBack').onclick=leaveWork;$('append').onclick=beginImport;
$('reverse').onclick=()=>{descending=!descending;batch=0;drawDetail(activeWork())};
$('describe').onclick=()=>{
 const w=activeWork();
 resetLookup();$('metadataSearch').open=false;$('metadataQuery').value=w.name.trim().slice(0,80);
 $('metadataPrivacy').textContent=(w.private?'秘密书架 · ':'')+'联网时只向 Bangumi 提交上方搜索词，可先修改。';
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
function syncChoice(w){
 const list=selectedChapters(w),n=list.length;
 $('allChapters').checked=n===w.episodes.length;
 $('allChapters').indeterminate=n>0&&n<w.episodes.length;
 $('pickCount').textContent=n?'已选 '+n+' '+w.unit:'';
 $('makePicked').disabled=$('sendPicked').disabled=!n||converting||w.books.some(busy)
}
$('allChapters').onchange=()=>{
 const w=activeWork(),checked=$('allChapters').checked;
 chosenEpisodes.clear();
 if(checked)for(const e of w.episodes)chosenEpisodes.add(episodeKey(e));
 drawDetail(w)
};
$('makePicked').onclick=()=>prepareCollection(selectedChapters(activeWork()),false);
$('sendPicked').onclick=()=>prepareCollection(selectedChapters(activeWork()),true);
async function loginAmazon(){
 await api('archive-login',{});notify('请在独立 Edge 窗口完成登录或验证。已提交的文件不会重发。')
}
$('archiveLogin').onclick=loginAmazon;
$('autoArchive').onchange=()=>{$('archiveSettings').hidden=!$('autoArchive').checked};
function archiveResults(w){
 const list=$('archiveList');list.replaceChildren();
 const tasks=w.books.flatMap(b=>b.archives||[]);list.hidden=!tasks.length;
 if(!tasks.length)return;
 const pending=tasks.filter(t=>t.state!=='done'),complete=tasks.length-pending.length;
 const summary=node('div','row'),label=node('b','',complete===tasks.length?'已归档 · '+complete+' 册':'Kindle 归档 · '+complete+' / '+tasks.length+' 册');
 summary.append(label);
 if(pending.some(t=>t.state==='login')){
  const btn=node('button','spacer','登录或验证');btn.onclick=loginAmazon;summary.append(btn)
 }
 list.append(summary);
 for(const task of pending){
  const row=node('div','row archiveItem'),item=node('div'),desc=node('small','',task.detail);
  item.append(node('span','',task.stem+' → '+task.folder),desc);row.append(item);
  if(['manual','waiting'].includes(task.state)){
   const retry=node('button','text spacer','仅重试归档');
   retry.onclick=async()=>{retry.disabled=true;try{await api('archive-retry',{id:task.id});await refresh()}finally{retry.disabled=false}};
   row.append(retry)
  }
  list.append(row)
 }
 if(complete)list.append(node('small','',Array.from(new Set(tasks.filter(t=>t.state==='done').map(t=>t.folder))).join(' · ')))
}
function workResults(w){
 archiveResults(w);
 const jobs=w.books.filter(b=>b.progress).sort((a,b)=>b.jobTime-a.jobTime);
 const job=jobs.find(busy)||jobs[0];
 $('jobMessage').hidden=!job;
 $('jobMessage').textContent=job?.progress||'';
 $('jobMessage').classList.toggle('jobWarning',!!job&&['失败','已中断','发送未完成'].includes(job.status));
 const files=w.books.flatMap(b=>b.exports.map((f,index)=>({b,f,index}))).sort((a,b)=>(b.f.created||0)-(a.f.created||0));
 $('workFiles').hidden=!files.length;$('fileCount').textContent='已制作的 EPUB · '+files.length;
 $('fileLinks').replaceChildren(...files.map(({b,f,index})=>{
  const row=node('div','row resultRow'),name=node('span','',f.name),read=node('button','','阅读'),reveal=node('button','','访达显示');
  read.disabled=reveal.disabled=!loc(b).online;
  read.onclick=()=>readBook(b,f.name);
  reveal.onclick=async()=>{
   await auth(b);const x=await api(link('output/'+b.id+'/'+index,b.id));
   if(activeWork()?.books.some(x=>x.id===b.id)&&x.path.endsWith('/'+f.name))native('reveal',x.path)
  };
  name.title=f.name;row.append(name,node('small','spacer',(b.sealed||f.sealed?'已加密 · ':'')+size(f.size)),read);if(!b.sealed&&!f.sealed)row.append(reveal);return row
 }))
}
async function prepareCollection(list,send){
 if(!list.length||converting)return;
 const w=activeWork(),head=list[0],last=list.at(-1);
 const offline=list.find(e=>!loc(e.b).online);
 if(offline)return notify('「'+offline.label+'」存储位置离线，请重新连接后制作。');
 const count=list.length,pages=list.reduce((n,e)=>n+e.end-e.start+1,0);
 const span=count===1?(head.label===w.name?'':' · '+head.label):count===w.episodes.length?' · 全 '+count+' '+w.unit:
  last.index-head.index+1===count?' · 第 '+(head.index+1)+'–'+(last.index+1)+' '+w.unit:' · 选集 '+count+' '+w.unit;
 $('checkSelection').textContent='拼页校对';
 const plan={list:list.map(e=>({...e,marks:{}})),send,work:workId,mode};pendingCollection=plan;
 $('archivePlan').hidden=!send;
 $('autoArchive').checked=false;
 $('archiveName').value=(w.books.flatMap(b=>b.archives||[])[0]?.folder||w.name).slice(0,80);
 $('archiveSettings').hidden=!$('autoArchive').checked;
 $('collectionHeading').textContent=send?'制作并发送到 Kindle':'制作 EPUB';
 $('collectionTitle').value=(w.name+span).slice(0,80);
 $('collectionList').replaceChildren(...list.map(e=>{
  const row=node('div','row');row.append(node('span','ordinal',numberLabel(e.index)),node('b','',e.label),node('small','spacer',e.b.format+' · '+(e.end-e.start+1)+' 页'));return row
 }));
 $('collectionNote').textContent='共 '+count+' '+w.unit+' · 原稿 '+pages+' 页 · '+(count>1?'按正序合为一本，保留目录。':'只制作勾选的章节。')+'成品保存至'+(head.b.demo?'本机样书目录':label(loc(head.b)))+'。';
 const target=makeForm.elements.namedItem('target');target.value=send?'mail':'web';target.disabled=send;
 target.querySelector('option[value="mail"]').textContent=send?'邮件':'邮件 34 MB';
 $('collectionSettings').open=false;
 $('setupForSend').hidden=!send;
 $('recipientInfo').hidden=!send;$('recipientInfo').textContent=send?'正在读取 Kindle 地址…':'';
 $('submitCollection').disabled=send;
 $('submitCollection').textContent=send?'确认制作并发送':'开始制作';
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
$('submitCollection').onclick=async()=>{
 const plan=pendingCollection,title=$('collectionTitle').value.trim();
 if(!plan||converting||plan.work!==workId||plan.mode!==mode)return;
 if(!title)return notify('请填写书名');
 const {list,send,recipient}=plan;
 if(send&&!recipient)return;
 converting=true;$('submitCollection').disabled=true;
 try{
  const d=Object.fromEntries(new FormData(makeForm));
  d.quality=+d.quality;d.title=title;d.send=send;d.tokens={};
  if(send){d.target='mail';d.recipient=recipient;d.sender=plan.sender;
   d.autoArchive=$('autoArchive').checked;
   if(d.autoArchive){d.archiveName=$('archiveName').value.trim();if(!d.archiveName)return notify('请填写收藏夹名称')}
  }
  d.chapters=list.map(e=>({id:e.b.id,start:e.start,end:e.end,label:e.label,marks:e.marks}));
  for(const b of new Map(list.map(e=>[e.b.id,e.b])).values()){
   if(plan!==pendingCollection||mode!==plan.mode)return;
   if(b.private){await auth(b);d.tokens[b.id]=tokens[b.id]}
  }
  if(plan!==pendingCollection||mode!==plan.mode||!$('collectionBox').open)return;
  await api('collection',d);
  if(plan===pendingCollection){
   chosenEpisodes.clear();$('collectionBox').close();$('workFiles').open=true;
   notify(send?'已加入制作和发送队列':'已加入制作队列')
  }
  await refresh()
 }finally{
  converting=false;$('submitCollection').disabled=false;
  if(activeWork())syncChoice(activeWork())
 }
};

let visionRev=0,autoQueries={sfw:false,nsfw:false};
function showLookupState(enabled){
 $('lookupSummary').textContent=enabled?'优先联网 · 本地 AI 备选已开启':'优先联网 · 本地 AI 已关闭'
}
function updateImportQuery(){
 const priv=$('importMode').value==='nsfw';
 $('importOnline').checked=autoQueries[priv?'nsfw':'sfw'];
 $('importOnlineText').textContent=priv?'自动联网查询，将秘密书架的书名或编号发送给 Bangumi':'自动联网查询，将书名或编号发送给 Bangumi'
}
$('importMode').onchange=updateImportQuery;
function aiState(message,error=false){
 $('aiState').textContent=message;$('aiState').dataset.error=String(error)
}
function aiSummary(){
 aiState($('useVision').checked&&$('aiModel').value.trim()?'已选择本地 AI。联网有结果时不读取图片。':'仅联网查询，不调用本地 AI。')
}
async function lookupSettings(){
 const seq=++visionRev,from=$('describeBox').open?$('describeBox'):$('preferenceBox');
 const opts=await api('vision-settings');
 if(seq!==visionRev||!from.open)return;
 $('autoSfw').checked=opts.autoSfw;$('autoNsfw').checked=opts.autoNsfw;
 $('useVision').checked=opts.enabled;$('aiPort').value=opts.port;$('aiModel').value=opts.model;
 $('visionModels').hidden=true;$('visionModels').replaceChildren();$('listVision').disabled=false;
 $('aiGuide').hidden=true;$('aiExplain').setAttribute('aria-expanded','false');
 aiSummary();modal('lookupBox');$('lookupBox').scrollTop=0
}
$('openLookup').onclick=lookupSettings;
$('lookupBox').onclose=()=>{visionRev++;$('aiModel').value='';$('visionModels').replaceChildren()};
$('aiExplain').onclick=()=>{$('aiGuide').hidden=!$('aiGuide').hidden;$('aiExplain').setAttribute('aria-expanded',String(!$('aiGuide').hidden))};
$('aiPort').oninput=()=>{
 visionRev++;$('listVision').disabled=false;$('visionModels').hidden=true;$('visionModels').replaceChildren();
 $('aiModel').value='';$('useVision').checked=false;aiSummary()
};
$('useVision').onchange=()=>{
 if($('useVision').checked&&!$('aiModel').value.trim())aiState('请先读取模型或填写模型标识。留空保存会关闭本地 AI。');
 else aiSummary()
};
$('aiModel').oninput=()=>{$('useVision').checked=!!$('aiModel').value.trim();aiSummary()};
$('visionModels').onchange=()=>{$('aiModel').value=$('visionModels').value;$('aiModel').oninput()};
function aiPort(){return $('aiPort').value===''?1234:Number($('aiPort').value)}
$('listVision').onclick=async()=>{
 const seq=++visionRev;
 $('listVision').disabled=true;$('visionModels').hidden=true;aiState('正在读取本机模型列表，不发送图片…');
 try{
  const {models}=await api('vision-models',{port:aiPort()});
  if(seq!==visionRev||!$('lookupBox').open)return;
  if(!models.length)return aiState('已连接，但模型列表为空。请先加载视觉模型。',true);
  $('visionModels').replaceChildren(new Option('选择本机视觉模型',''),...models.map(m=>new Option(m,m)));
  $('visionModels').hidden=false;
  aiState('读取到 '+models.length+' 个模型。请选择支持图片输入的本机模型。')
 }catch(e){if(seq===visionRev)aiState(e.message,true)}
 finally{if(seq===visionRev)$('listVision').disabled=false}
};
$('saveLookup').onclick=async()=>{
 const model=$('aiModel').value.trim(),enabled=$('useVision').checked&&!!model;
 const data={enabled,model,port:aiPort(),autoSfw:$('autoSfw').checked,autoNsfw:$('autoNsfw').checked};
 if(!model&&(!Number.isInteger(data.port)||data.port<1024||data.port>65535))data.port=1234;
 $('saveLookup').disabled=true;
 try{
  await api('vision-settings',data);
  autoQueries={sfw:data.autoSfw,nsfw:data.autoNsfw};showLookupState(enabled);
  $('lookupBox').close();notify(enabled?'已保存，优先联网，查不到再用本地 AI':'已保存，仅联网查询')
 }catch(e){aiState(e.message,true)}
 finally{$('saveLookup').disabled=false}
};

let catalogueRev=0,activeLookup=null;
const importedResults=new Map(),queuedImports={sfw:new Set(),nsfw:new Set()};
let lookupQueue=Promise.resolve();
function discardLookups(){
 catalogueRev++;activeLookup=null;importedResults.clear();lookupQueue=Promise.resolve();
 for(const id of ['metaName','metaAuthor','metaSummary','metadataQuery'])$(id).value='';
 $('metaCover').replaceChildren();$('metadataMatches').replaceChildren();$('metadataStatus').textContent=''
}
function lookupLabel(w){
 const result=importedResults.get(w.cover.id);
 return !result?'联网查资料':result.pending?'查询中…':result.items?.length?'核对资料':result.failed?'查询失败 · 查看':'未查到 · 查看'
}
async function queryTitles(b,query,valid,progress,localOnly=false){
 let reason='未查到匹配作品。',failed=false;
 if(!localOnly){
  progress('正在联网查询 Bangumi…');
  try{
   const {items}=await api('catalogue',{query,private:!!b.private});
   if(!valid())return;
   if(items.length)return {items,network:true,message:'找到 '+items.length+' 条候选资料。点击填入，核对后再保存。'}
  }catch(e){reason='联网查询失败，请检查网络或稍后重试。';failed=true}
 }else reason='联网结果不匹配。';
 if(!valid())return;
 if(b.demo)return {items:[],failed,message:reason};
 let conf;
 try{conf=await api('vision-settings')}catch(e){return {items:[],failed:true,message:reason+' 无法读取检索设置。',settings:true}}
 if(!valid())return;
 if(!conf.enabled||!conf.model)return {items:[],failed,message:reason+' 可改用原名、简称或编号重试，也可以手动填写。'};
 progress(reason+' 正在用本地 AI 查验第一页…');
 let grant;
 try{
  if(b.private)grant=await api('unlock/'+b.id,{});
  if(!valid())return;
  const item=await api('first-title/'+b.id+(grant?'?token='+grant.token:''),{unmatched:true,fallback:true});
  if(!valid())return;
  return {items:[item],message:reason+' 本地 AI 提供了简体中文书名建议，请对照原题核实。'}
 }catch(e){
  return {items:[],failed:true,settings:true,message:reason+'\n本地 AI 查验失败，原书名已保留。'+e.message}
 }finally{
  if(grant)api('lock',{[b.id]:grant.token}).catch(()=>{})
 }
}
function enqueueImports(ids,target){
 for(const id of ids)queuedImports[target].add(id);
 processImports()
}
function processImports(){
 const pending=queuedImports[mode];
 if(!pending.size)return;
 const generation=rev;
 for(const w of workList){
  const ids=w.books.filter(b=>pending.has(b.id)).map(b=>b.id);
  if(!ids.length||w.demo)continue;
  for(const id of ids)pending.delete(id);
  const b=w.cover,key=b.id,query=w.name.trim().slice(0,80);
  if(!query||importedResults.has(key))continue;
  const record={pending:true,query,message:'等待联网查询…'};
  importedResults.set(key,record);
  const valid=()=>generation===rev&&importedResults.get(key)===record&&workList.some(x=>x.cover.id===key&&x.name===w.name);
  const update=()=>{
   if(!valid())return;
   if(activeLookup===record&&$('describeBox').open)presentLookup(record,catalogueRev);
   if(activeWork()?.cover.id===key)$('lookupWork').textContent=lookupLabel(w)
  };
  lookupQueue=lookupQueue.then(async()=>{
   if(!valid())return;
   const response=await queryTitles(b,query,valid,message=>{record.message=message;update()});
   if(!valid()||!response)return;
   Object.assign(record,response,{pending:false});update();
   if(!workId&&!document.querySelector('dialog[open]'))drawWorks();
   if(record.failed&&!document.querySelector('dialog[open]'))notify(record.message)
  }).catch(()=>{if(valid()){record.pending=false;record.failed=true;record.message='查询失败，原书名已保留。';update()}})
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
 results.replaceChildren();results.scrollTop=0;$('metadataStatus').textContent=record.message;
 $('lookup').disabled=!!record.pending;
 if(record.pending)return;
 for(const item of record.items){
  const btn=node('button','metadataMatch');
  const detail=record.network?[item.original!==item.name?item.original:'',item.author,item.year].filter(Boolean).join(' · '):'原题　'+item.original;
  btn.append(node('b','',item.name),node('small','',detail));
  if(item.summary)btn.append(node('span','',item.summary.slice(0,74)));
  btn.onclick=()=>{
   if(seq!==catalogueRev||!$('describeBox').open)return;
   $('metaName').value=item.name;
   if(record.network&&item.author)$('metaAuthor').value=item.author;
   if(record.network&&item.summary)$('metaSummary').value=item.summary;
   $('metadataSearch').open=false;notify(record.network?'已填入可用资料，请核对后保存':'只填入了书名，请核对后保存')
  };
  results.append(btn)
 }
 if(record.network&&!activeWork()?.demo){
  api('vision-settings').then(conf=>{
   if(seq!==catalogueRev||!$('describeBox').open||!conf.enabled||!conf.model)return;
   const alt=node('button','text','都不匹配，用本地 AI 查验第一页');
   alt.onclick=()=>runLookup(true);results.append(alt)
  }).catch(()=>{})
 }
 if(!record.items.length){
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
 $('lookup').disabled=true;
 try{
  const result=await queryTitles(b,query,valid,message=>{if(valid())$('metadataStatus').textContent=message});
  if(valid()&&result)presentLookup(result,seq)
 }finally{if(valid())$('lookup').disabled=false}
}
$('lookup').onclick=()=>runLookup();
$('lookupWork').onclick=()=>{
 const w=activeWork();if(!w)return;
 $('describe').click();$('metadataSearch').open=true;
 const record=importedResults.get(w.cover.id);
 if(record){activeLookup=record;$('metadataQuery').value=record.query;presentLookup(record,catalogueRev)}
 else runLookup()
};

let fileProof=null,proofJob=null,proofSeq=0;
function startProof(files,form,origin,first=1){
 if(!files?.length)return;
 if(form.elements.mode.value==='strip'||form.elements.layout.value==='split')return notify('条漫分页或跨页拆分不使用拼页，请先切换到左右阅读和跨页横屏。');
 proofJob={files,form,origin};
 $('proofChapter').replaceChildren(...files.map((f,i)=>new Option(numberLabel(i)+'　'+f.label,i)));
 $('proofMode').value=form.elements.mode.value;
 $('proofFill').checked=form.elements.fill.checked;
 modal('proofBox');showProof(first)
}
$('checkFile').onclick=()=>startProof([fileProof],$('options'),$('checkFile'),+$('range').value);
$('checkSelection').onclick=()=>startProof(pendingCollection?.list,makeForm,$('checkSelection'));
const proofEntry=()=>proofJob.files[+$('proofChapter').value];
async function showProof(n){
 if(!proofJob)return;
 const seq=++proofSeq,{form}=proofJob,f=proofEntry(),len=f.end-f.start+1;
 n=Math.min(len,Math.max(1,Math.floor(n)||1));
 if(f.marks[n-1]==='join')n--;
 const pane=$('proofImages');pane.replaceChildren();$('proofPage').value=n;$('proofPage').max=len;
 $('proofCount').textContent='/ '+len;$('proofPrev').disabled=n===1;$('proofNext').disabled=n+(f.marks[n]==='join'?2:1)>len;
 $('proofTotal').textContent=Object.keys(f.marks).length+' 处标记';
 $('proofInfo').textContent='正在读取原稿…';$('proofDims').textContent='';
 for(const btn of $('proofTools').children){
  btn.classList.toggle('on',btn.dataset.mark===(f.marks[n]||'auto'));
  btn.disabled=btn.dataset.mark==='join'&&n===len
 }
 $('resetMarks').disabled=!Object.keys(f.marks).length;
 $('proofTip').textContent='按当前两页试排，整章按顺序匹配。手动标记优先，仅对本次制作生效。'+($('proofFill').checked?'横屏拉伸铺满，比例可能变化。':'等比保留画面，可能留白。');
 try{
  if(f.b.private&&!tokens[f.b.id])await auth(f.b);
  if(seq!==proofSeq)return;
  const d=Object.fromEntries(new FormData(form));d.quality=+d.quality;
  const r=await api(link('proof/'+f.b.id,f.b.id),{...d,marks:f.marks,start:f.start,end:f.end,page:n});
  if(seq!==proofSeq)return;
  for(const item of r.images){
   const im=node('img');im.alt='排版预览';im.src='data:image/jpeg;base64,'+item.data;pane.append(im)
  }
  const range='原稿 '+(n+f.start-1)+(n<len?'–'+(n+f.start):'')+' 页';
  $('proofInfo').textContent=range+' · '+r.note;
  $('proofDims').textContent=r.images.map(i=>i.size.join(' × ')).join('  /  ')
 }catch(err){if(seq===proofSeq)$('proofInfo').textContent=err.message}
}
$('proofChapter').onchange=()=>showProof(1);
$('proofMode').onchange=()=>{proofJob.form.elements.mode.value=$('proofMode').value;showProof(+$('proofPage').value)};
$('proofFill').onchange=()=>{proofJob.form.elements.fill.checked=$('proofFill').checked;showProof(+$('proofPage').value)};
$('proofPage').onchange=e=>showProof(+e.target.value);
$('proofPage').onkeydown=e=>{if(e.key==='Enter')e.target.blur()};
$('proofPrev').onclick=()=>showProof(+$('proofPage').value-1);
$('proofNext').onclick=()=>{const n=+$('proofPage').value;showProof(n+(proofEntry().marks[n]==='join'?2:1))};
$('proofTools').onclick=e=>{
 const key=e.target.dataset.mark;if(!key)return;
 const n=+$('proofPage').value,marks=proofEntry().marks;
 if(key==='auto')delete marks[n];
 else{
  if(key==='join'&&marks[n+1]){
   if(!confirm('下一页已有标记，改为与当前页拼合？'))return;
   delete marks[n+1]
  }
  marks[n]=key
 }
 showProof(n)
};
$('resetMarks').onclick=()=>{proofEntry().marks={};showProof(+$('proofPage').value)};
$('proofBox').onclose=()=>{
 proofSeq++;$('proofImages').replaceChildren();$('proofChapter').replaceChildren();
 if(proofJob){
  const count=proofJob.files.reduce((s,f)=>s+Object.keys(f.marks).length,0);
  proofJob.origin.textContent='拼页校对'+(count?' · '+count+' 处标记':'')
 }
 proofJob=null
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
  const e=w.resume,b=e.b,online=loc(b).online;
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
 $('mailNote').textContent=savedMail?.sender&&!same?'更换账号或服务器需重新填写凭据。保存后旧凭据仍在本机钥匙串中。':'凭据保存在 Mac 钥匙串。保存时不验证登录，也不发邮件。'
}
$('mailProvider').onchange=()=>{$('mailKey').value='';mailFields()};
$('smtpSecurity').onchange=()=>{$('smtpPort').value=$('smtpSecurity').value==='ssl'?465:587;$('mailKey').value='';mailFields()};
for(const id of ['smtpHost','smtpPort','mailFrom'])$(id).oninput=()=>{$('mailKey').value='';mailFields()};
$('openMail').onclick=$('mailSetup').onclick=$('setupForSend').onclick=async()=>{
 const owner=$('locations').open?$('locations'):($('preferenceBox').open?$('preferenceBox'):$('collectionBox'));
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
  notify(clear?'已清除发送设置':'设置已保存，未发送邮件')
 }finally{
  $('mailSave').disabled=false;
  $('mailClear').disabled=!savedMail?.sender
 }
}
$('mailSave').onclick=()=>saveMail(false);
$('mailClear').onclick=()=>saveMail(true);
