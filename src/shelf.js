'use strict';
const $=i=>document.getElementById(i), node=(tag,cls='',text='')=>{const n=document.createElement(tag);n.className=cls;n.textContent=text;return n};
const icons={gear:'M9.5 3 10 1.8h4L14.5 4l2 .9 2.1-1.1 2.6 2.8-1.1 2.1.8 1.9 2.1.6v3.3l-2.2.6-.8 1.8 1 2-2.7 2.5-2-1-1.8.7-.6 1.7h-3.8l-.6-2-1.9-.9-2 1-2.6-2.7 1-1.9-.8-2L1 14v-3.5L3.2 10l.8-2-1-2 2.7-2.3 2 1 1.8-.7zM15.5 12a3.5 3.5 0 1 1-7 0 3.5 3.5 0 0 1 7 0',mail:'M3 5h18v14H3zM3 6l9 7 9-7',check:'M4 12l5 5L20 6',history:'M3 5v5h5M3.3 10a9 9 0 1 1 1.6 7M12 7v5l3.5 2',drive:'M5 4h14l3 11v5H2v-5zM2 15h20M6 17.5h1m3 0h1',shield:'M12 2 3 6v5q0 7 9 11 9-4 9-11V6zM8 12l3 3 5-6',eyeoff:'M3 3l18 18M4 6Q2 8 1 12q5 10 15 7M8 5q10-3 15 7l-3 4M9 9a4 4 0 005 6',eye:'M1 12Q12-5 23 12 12 29 1 12zM16 12a4 4 0 11-8 0 4 4 0 018 0',plus:'M12 4v16M4 12h16',search:'M18 10a8 8 0 11-16 0 8 8 0 0116 0M16 16l6 6',sort:'M2 6h13M2 12h9M2 18h6M19 4v16m-4-4 4 4 4-4',folder:'M2 6q0-2 2-2h5l3 3h9q1 0 1 2v10H2zM2 10h20',more:'M4 12h.5m7.5 0h.5m7 0h.5'};
function icon(name){const i=node('i');i.innerHTML='<svg viewBox="0 0 24 24" aria-hidden="true" fill="none" stroke="currentColor" stroke-width="'+(name==='more'?3.5:1.7)+'" stroke-linecap="round" stroke-linejoin="round"><path d="'+icons[name]+'"/></svg>';return i}
document.querySelectorAll('[data-icon]').forEach(i=>i.replaceWith(icon(i.dataset.icon)));
let mode='sfw',byName=false,books=[],roots=[],demos=true,current=null,editing=null,files=[],chosenPath='',tokens={},rev=0,refreshId=0,timer,uploading=false,detailNonce=0;
const native=(action,value='')=>{if(window.chrome?.webview){window.chrome.webview.postMessage({action,value});return}
 let bridge=window.webkit?.messageHandlers?.ink;if(!bridge)throw Error('请在墨架 App 内使用。');bridge.postMessage({action,value})};
if(window.chrome?.webview){
 document.addEventListener('keydown',e=>{
  if(!e.ctrlKey||e.altKey||e.shiftKey)return;
  if(e.key.toLowerCase()==='o'){e.preventDefault();native('direct')}
  if(e.key===','){e.preventDefault();window.openPreferences()}
  if(e.key.toLowerCase()==='r'){e.preventDefault();window.hidePrivate()}
 });
}
const active=()=>roots.find(r=>r.active),loc=b=>roots.find(r=>r.id===b.loc),label=r=>r.id==='local'?'本机书库':r.path.split(/[\\/]/).at(-2)||'外部存储',busy=b=>['制作中','排队中'].includes(b.status);
function size(n){return n>=1e9?(n/1e9).toFixed(1)+' GB':n>=1e6?(n/1e6).toFixed(1)+' MB':Math.ceil(n/1024)+' KB'}
async function api(path,data){
 const r=await fetch(path,data===undefined?{cache:'no-store'}:{method:'POST',headers:{'X-Ink':'inkshelf',...(data instanceof FormData?{}:{'Content-Type':'application/json'})},body:data instanceof FormData?data:JSON.stringify(data)});
 const v=await r.json().catch(()=>({error:r.status===403?'清晰预览已锁定，请重新打开。':'请求失败，请检查文件和磁盘状态。'}));
 if(!r.ok||v.error)throw Error(v.error||'操作失败');return v
}
function notify(s){
 let parent=[...document.querySelectorAll('dialog[open]')].at(-1);
 clearTimeout(timer);document.querySelectorAll('.note').forEach(n=>n.remove());$('toast').hidden=true;
 let n=$('toast');if(parent){n=node('div','note');parent.append(n)}
 n.hidden=false;n.textContent=s;timer=setTimeout(()=>n.hidden=true,4400)
}
window.onunhandledrejection=e=>notify(e.reason?.message||'请重试');
function modal(i){closeHistory();clearCovers();const box=$(i);box.querySelector('.note')?.remove();if(!box.open)box.showModal()}
document.querySelectorAll('.exit').forEach(b=>b.onclick=()=>b.closest('dialog').close());
window.openPreferences=()=>{
 if(document.querySelector('dialog[open]'))return;
 modal('preferenceBox')
};
$('appPreferences').onclick=window.openPreferences;
$('openStorage').onclick=locations;
$('viewLibraryKey').onclick=()=>{
 if($('preferenceBox').open)native('keySheet')
};
function link(path,i){return path+(tokens[i]?'?token='+tokens[i]:'')}
function conceal(){
 const prev=tokens;tokens={};detailNonce++;
 if(Object.keys(prev).length)api('lock',prev).catch(()=>{});
 clearCovers();$('stageCover').replaceChildren();$('page').removeAttribute('src');$('detailTitle').textContent='';$('outputs').replaceChildren();current=null;
}
function setMode(m){
 if(uploading&&m!=='sfw')return;
 closeQuick();discardLookups();closeHistory();workList=[];clearCovers();chosenEpisodes.clear();workId=null;$('home').hidden=false;$('workView').hidden=true;$('workArt').replaceChildren();$('episodes').replaceChildren();rev++;conceal();document.querySelectorAll('dialog[open]').forEach(b=>b.close());
 $('workNames').replaceChildren();
 $('workTitle').textContent=$('author').textContent=$('summary').textContent=$('crumb').textContent='';
 $('grid').replaceChildren();$('toast').hidden=true;books=[];mode=m;$('search').value='';files=[];
 $('sfw').classList.toggle('active',m==='sfw');$('nsfw').classList.toggle('active',m==='nsfw');
 for(let i of ['sfw','nsfw'])$(i).setAttribute('aria-pressed',String(i===m));
 $('title').textContent=m==='sfw'?'我的书架':'秘密书架';$('number').textContent='';$('hint').textContent='';
 $('alert').hidden=true;refresh();
}
for(const m of ['sfw','nsfw'])$(m).onclick=()=>setMode(m);
function hidePrivate(){
 if(mode==='nsfw'||($('importBox').open&&$('importMode').value==='nsfw'))setMode('sfw');
}
window.hidePrivate=hidePrivate;
document.addEventListener('visibilitychange',()=>{if(document.hidden&&mode==='nsfw'&&!$('importBox').open&&!$('locations').open)hidePrivate()});
window.addEventListener('pagehide',()=>{clearCovers();conceal();$('grid').replaceChildren()});
window.addEventListener('keydown',e=>{
 if(e.defaultPrevented||$('reader').open||$('printBox').open)return;
 if(e.key==='Escape'&&!$('recentPanel').hidden){closeHistory();$('recentBtn').focus();return}
 if(e.key==='Escape'&&!document.querySelector('dialog[open]')){if(workId)leaveWork();else if(mode==='nsfw')hidePrivate()}
 if($('details').open&&!['SELECT','INPUT'].includes(e.target.tagName)){
  if(e.key==='ArrowRight')$('next').click();if(e.key==='ArrowLeft')$('prev').click()
 }
});
let workflow={};
async function refresh(){
 const seq=++refreshId;
 let v=await api('books?mode='+mode);if(seq!==refreshId)return;
 const changed=JSON.stringify([v.books,v.locations,v.demos])!==JSON.stringify([books,roots,demos]);
 workflow=v.defaults||workflow;
 if(!changing)readerVersion=v.readerVersion||'made';
 books=v.books;roots=v.locations;demos=v.demos;autoQueries=v.autoQueries||autoQueries;autoAI=v.autoAI||autoAI;showLookupState(v.visionEnabled,v.visionProvider,v.visionBase);activeAI.manualAI=!!v.manualAI;
 if(changed||(!workId&&!$('grid').children.length))draw();
 processImports();
 if(current){current=books.find(b=>b.id===current.id);if(!current)$('details').close();else if(changed)buildInfo()}
 if($('importBox').open)showDest()
}
function draw(){
 const r=active();if(!r)return;
 $('current').textContent='新书保存至　'+label(r)+(r.online?'':' · 离线');$('current').title=r.path;
 $('samples').textContent=demos?'隐藏样书':'显示样书';
 $('hint').textContent=mode==='nsfw'?'悬停查看封面，移开立即模糊。点击封面进入目录。按 Esc 返回普通书架。':demos?'内置样书可体验选话和续读。打开阅读可直接查看本地文件。':'';
 $('alert').hidden=r.online;$('alert').textContent=r.online?'':'当前存储位置离线，请接入磁盘或选择其他位置。';
 drawWorks()
}
$('order').onclick=()=>{byName=!byName;$('order').querySelector('span').textContent=byName?'书名排序':'最近导入';draw()};
$('search').oninput=()=>draw();
$('samples').onclick=async()=>{clearCovers();await api('prefs',{demos:!demos});await refresh()};
async function locations(){
 clearCovers();
 modal('locations');$('pickConfirm').hidden=true;await refresh();const stats=await api('storage');
 $('roots').replaceChildren();
 for(let r of roots){
  let item=node('div','row root'+(r.active?' active':'')),info=node('div'),m=stats.stats.find(x=>x.loc===r.id);
  info.append(node('b','',label(r)+(r.online?'':' · 离线')),node('p','',r.path),node('p','',m?m.n+' 本 · 原稿 '+size(m.size)+' · 成品 '+size(m.export)+(m.free===null?'':' · 可用 '+size(m.free)):'尚未导入书籍'));
  let btn=node('button','spacer',r.active?'使用中':r.online?'设为默认':'重试');btn.disabled=!!r.active&&r.online;
  btn.onclick=async()=>{if(!r.online)return locations();await api('location',{id:r.id});await locations()};
  item.append(info,btn);$('roots').append(item)
 }
 $('srSize').textContent='超分缓存　'+size(stats.srBytes||0);$('srClear').disabled=!stats.srBytes;
 $('cacheSize').textContent='去纹缓存　'+size(stats.cache);$('clean').disabled=!stats.cache;
}
$('disk').onclick=$('change').onclick=$('importChange').onclick=locations;
$('choose').onclick=()=>native('choose');
window.receiveFolder=path=>{if(!$('locations').open)return;chosenPath=path;$('path').textContent=path;$('pickConfirm').hidden=false;$('pickConfirm').scrollIntoView({block:'nearest'})};
$('cancelPick').onclick=()=>$('pickConfirm').hidden=true;
$('confirmPick').onclick=async()=>{if(!chosenPath)return;await api('location',{path:chosenPath});chosenPath='';await locations()};
$('clean').onclick=async()=>{if(confirm('仅清理去纹缓存？原稿和成品会保留。')){await api('clear',{});await locations()}};
let scans=new Map(),scanReady=false;
function resetScan(){
 scans.clear();scanReady=false;$('scanBox').hidden=true;$('scanRows').replaceChildren();$('scanHelp').textContent='';
}
$('importBox').addEventListener('close',()=>{if(!$('importBox').open){files=[];$('files').value='';resetScan()}});
function countScans(){
 let count=0,pages=0,error='';
 for(const f of files){
  const r=scans.get(f);
  if(!r||r.error){error='请重新选择可读取的漫画。';continue}
  const custom=r.select.value==='custom';r.input.hidden=!custom;
  const starts=custom?r.input.value.trim().split(/[，,、\s]+/).map(Number):r.select.value==='whole'?[1]:null;
  const ok=!custom||(starts[0]===1&&starts.every((x,i)=>Number.isInteger(x)&&x<=r.pages&&(!i||x>starts[i-1])));
  if(!ok)error='起始页从 1 开始，按递增顺序填写，不能超过总页数。';
  r.plan={digest:r.digest,starts};count+=(starts||r.starts).length;pages+=r.pages
 }
 scanReady=!error&&files.length>0;
 $('importScanSummary').textContent=files.length+' 个文件'+(error?' · 请核对章节':' · 预计 '+count+' 章 · '+pages+' 页');
 $('scanBox').classList.toggle('invalid',!!error);
 $('scanHelp').textContent=error||(files.length>1?'属于同一部漫画时，填写上方作品名。重复版本会合并。':'请核对章节数，再点下方导入。');
 showDest()
}
async function scanFiles(list){
 resetScan();$('scanBox').hidden=false;
 $('importScanSummary').textContent='正在本机检测 '+list.length+' 个文件的章节…';
 const order=list.slice(),form=new FormData();for(const f of order)form.append('books',f);
 try{
  const {rows}=await api('import-scan',form);
  if(files!==list||!$('importBox').open)return;
  rows.forEach((r,i)=>{
   const f=order[i],row=node('div');scans.set(f,r);r.row=row;
   row.append(node('div','',f.name+' · '+(r.error||r.pages+' 页')));
   if(r.error)return;
   const sel=r.select=node('select'),input=r.input=node('input');
   sel.ariaLabel='章节识别 · '+f.name;
   if(r.starts.length>1)sel.add(new Option('按目录分为 '+r.starts.length+' 章','auto'));
   sel.add(new Option(r.starts.length>1?'整个文件算 1 章':'未检测到分章 · 算 1 章','whole'));
   if(r.pages>1)sel.add(new Option('自定义每章起始页','custom'));
   input.value=r.starts.join(', ');input.ariaLabel='每章起始页，用逗号分隔';input.placeholder='例如 1, 21, 43';
   const hint=node('small','','每章的第一页，例如 1, 21, 43');
   sel.onchange=()=>{hint.hidden=sel.value!=='custom';countScans()};hint.hidden=true;
   input.oninput=countScans;row.append(sel,hint,input)
  });
  for(const f of files)$('scanRows').append(scans.get(f).row);
  countScans()
 }catch(e){if(files===list)$('importScanSummary').textContent='检测失败，请重新选择文件。'+e.message}
}

function showDest(){
 const r=active();$('importPath').textContent='保存到 '+r.path+(r.online?'':'（离线）');
 $('submit').disabled=!files.length||!r.online||uploading||!scanReady;
}
function beginImport(){
 if(uploading)return notify('正在导入，请稍候。');
 clearCovers();
 $('pdfOptions').hidden=true;$('pdfMode').value='auto';$('pdfVolume').value='';$('importSeries').disabled=false;
 resetScan();files=[];$('files').value='';$('importName').value='';$('importSeries').value=activeWork()?.name||'';$('single').hidden=true;
 $('pick').querySelector('b').textContent='选择或拖入漫画';$('importMode').value=mode;$('importSeries').setAttribute('list','workNames');updateImportQuery();
 showDest();modal('importBox')
}
function accept(list){
 if(!list.length)return;
 if(list.some(f=>!f.size||!/[.](epub|pdf|zip|cbz)$/i.test(f.name))||list.reduce((s,f)=>s+f.size,0)>=4*1024**3)return notify('请选择非空 EPUB、PDF、ZIP 或 CBZ，合计小于 4 GB。');
 files=list;scanFiles(list);previewPDFs(list);$('single').hidden=list.length!==1;$('importName').value=files[0].name.replace(/[.][^.]+$/,'');
 $('pick').querySelector('b').textContent=files.length===1?files[0].name:files.length+' 个文件 · '+size(files.reduce((s,f)=>s+f.size,0));showDest()
}
$('add').onclick=beginImport;$('pick').onclick=()=>$('files').click();$('files').onchange=e=>accept([...e.target.files]);
document.ondragover=e=>{e.preventDefault();if(!document.querySelector('dialog[open]'))document.body.classList.add('drag')};
document.ondragleave=e=>{if(!e.relatedTarget)document.body.classList.remove('drag')};
document.ondrop=e=>{e.preventDefault();document.body.classList.remove('drag');if(uploading||document.querySelector('dialog[open]:not(#importBox)'))return;if(!$('importBox').open)beginImport();accept([...e.dataTransfer.files])};
$('importBox').oncancel=e=>{if(uploading)e.preventDefault()};
$('submit').onclick=async()=>{
 if(uploading||!files.length||!scanReady)return;
 const requestRev=rev,d=new FormData(),target=$('importMode').value,online=$('importOnline').checked,policy={...activeAI,online,ai:activeAI.enabled&&$('importAI').checked};
 for(const f of files)d.append('books',f);
 d.append('chapterPlans',JSON.stringify(files.map(f=>scans.get(f).plan)));
 if(!$('pdfOptions').hidden){d.append('pdfMode',$('pdfMode').value);d.append('volume',$('pdfVolume').value)}
 if(($('pdfOptions').hidden||$('pdfMode').value!=='apart')&&activeWork()&&activeWork().books.length===1&&!activeWork().demo&&!activeWork().cover.series&&$('importSeries').value.trim()===activeWork().name&&target===mode)d.append('attach',activeWork().cover.id);
 d.append('title',$('importName').value.trim());d.append('mode',target);d.append('series',$('importSeries').value);d.append('loc',active().id);
 uploading=true;$('submit').textContent='导入中…';
 const controls=$('importBox').querySelectorAll('button,input,select');controls.forEach(e=>e.disabled=true);
 try{
  const r=await api('import',d);
  if(requestRev!==rev){await refresh();return}
  if(r.ids.length){files=[];$('files').value='';$('importBox').close();$('search').value='';await refresh();draw();if((online||policy.ai)&&requestRev===rev)enqueueImports(r.ids,target,policy)}
  const report='已导入 '+r.ids.length+' 个文件'+(r.paired?'，其中 '+r.paired+' 个已归入同一话的不同版本':'');
  if(requestRev!==rev)return;
  if(target==='nsfw'&&mode!=='nsfw')return notify(report+' · 秘密书架，未导入 '+r.failed.length+' 个文件');
  if(r.failed.length||r.notices?.length){$('reason').textContent=report+'。\n'+r.failed.concat(r.notices||[]).join('\n');modal('report')}
  else notify(report+' · '+(target==='nsfw'?'秘密书架':'普通书架'))
 }finally{uploading=false;importDisclosure();controls.forEach(e=>e.disabled=false);$('importAI').disabled=!activeAI.enabled;showDest()}
};
function editBook(b){
 clearCovers();
 $('pdfEdit').hidden=b.format!=='PDF';$('editVolume').value=b.info.volume||'';$('editPart').value=b.info.part||'';
 editing=b;$('editName').value=b.title;$('editSeries').value=b.series;$('editMode').value=b.private?'nsfw':'sfw';$('forget').hidden=!!b.demo;modal('editBox')
}
$('save').onclick=async()=>{
 if(!$('pdfEdit').hidden&&!$('editPart').reportValidity())return;
 await api('edit/'+editing.id,{volume:$('editVolume').value,part:$('editPart').value,title:$('editName').value,series:$('editSeries').value,mode:$('editMode').value});
 $('editBox').close();await refresh();notify('已保存至 '+($('editMode').value==='nsfw'?'秘密书架':'普通书架'))
};
$('forget').onclick=async()=>{
 if(!confirm('移出书架会保留磁盘文件，但加密文件和相关合订本可能无法再次打开。请先保留原件和书库备份。确认移出？'))return;
 await api('forget/'+editing.id,{});$('editBox').close();await refresh()
};
let hoveredCover=null;
function clearCovers(){
 const state=hoveredCover;
 if(!state)return;
 hoveredCover=null;
 clearTimeout(state.delay);
 state.el.classList.remove('peeking');
 state.image.remove();state.image.removeAttribute('src');
 state.release()
}
window.addEventListener('blur',clearCovers);
document.addEventListener('visibilitychange',()=>{if(document.hidden)clearCovers()});
function hoverCover(el,b){
 const leave=()=>{if(hoveredCover?.el===el)clearCovers()};
 el.onpointerleave=el.onpointercancel=leave;
 el.onpointerenter=event=>{
  if(event.pointerType==='touch'||event.buttons||mode!=='nsfw'||document.hidden)return;
  clearCovers();
  const image=node('img','hoverArt');image.alt='';image.draggable=false;
  const state={el,image,release:()=>{
   if(!state.token)return;
   const token=state.token;state.token=null;
   api('lock',{[b.id]:token}).catch(()=>{})
  }};
  hoveredCover=state;
  const here=()=>hoveredCover===state&&el.isConnected&&el.matches(':hover')&&mode==='nsfw'&&!document.hidden;
  // A short dwell avoids flashing artwork as the pointer crosses the shelf.
  state.delay=setTimeout(async()=>{
   if(!here())return;
   try{
    const {token}=await api('show-cover/'+b.id,{});state.token=token;
    if(!here())return;
    image.src='cover/'+b.id+'?cover='+token;
    await image.decode();
    if(here()){el.append(image);el.classList.add('peeking')}
   }catch{
    if(here())el.querySelector('.veil span').textContent='封面暂不可用'
   }finally{state.release()}
  },150)
 }
}
async function openBook(b){
 conceal();draw();

 const nonce=++detailNonce;
 if(b.private){
  const t=await api('unlock/'+b.id,{});
  if(nonce!==detailNonce||mode!=='nsfw'){await api('lock',{[b.id]:t.token});return}
  tokens[b.id]=t.token
 }
 fileProof={b,start:1,end:b.pages,label:b.title,marks:{}};$('reviewFile').checked=!!workflow.review;
 current=b;$('detailTitle').textContent=b.title;
 $('range').max=b.pages;applyBuildDefaults($('options'));$('page').onerror=()=>{if(current)notify('页面读取失败，请检查存储连接。')};
 $('stageCover').replaceChildren();
 if(b.private)$('stageCover').append(artFor(b,b.title,true));
 go(1);buildInfo();modal('details')
}
function go(n){
 if(!current)return;
 let b=current;n=Math.max(1,Math.min(n,b.pages));
 const hidden=!!b.private&&n===1;
 clearCovers();$('stageCover').hidden=!hidden;$('page').hidden=hidden;
 if(hidden)$('page').removeAttribute('src');
 else $('page').src=link('page/'+b.id+'/'+n,b.id);
 $('counter').textContent=n+' / '+b.pages;
 $('range').value=n;$('prev').disabled=n===1;$('next').disabled=n===b.pages;
 $('pageInfo').textContent=(b.demo?'样书 · ':'')+'原稿预览 · '+size(b.bytes)
}
$('next').onclick=()=>go(+$('range').value+1);$('prev').onclick=()=>go(+$('range').value-1);$('range').oninput=e=>go(+e.target.value);
$('details').onclose=()=>{conceal();draw()};
function buildInfo(){
 const b=current;
 $('buildDest').textContent=b.demo?'样书成品保存到本机样书目录。':'成品与原稿同目录 · '+label(loc(b));
 $('build').disabled=busy(b)||!loc(b).online;
 $('build').textContent=busy(b)?b.status:$('reviewFile').checked?'检测并预览':b.exports.some(f=>f.available)?'重新制作 EPUB':'制作 EPUB';
 $('progress').textContent=b.progress||'将保留高质量原版，超限时另生成压缩版或分册。';
 $('outputs').replaceChildren();
 for(let [i,f] of b.exports.entries()){
  if(!f.available)continue;
  let a=node('button','','打开所在位置 · '+size(f.size)+' · '+f.name);
  a.title=f.name;a.onclick=async()=>{const x=await api(link('output/'+b.id+'/'+i,b.id));if(current?.id===b.id)native('reveal',x.path)};
  const rd=node('button','','阅读 EPUB');rd.onclick=async()=>{
   if(!current)return;
   const selected=current;$('details').close();
   await new Promise(resolve=>$('details').addEventListener('close',resolve,{once:true}));
   await readBook(selected,f.name)
  };
  const controls=node('div','row exports');controls.append(rd);if(!b.sealed&&!f.sealed)controls.append(a);$('outputs').append(controls)
 }
}
$('reviewFile').onchange=buildInfo;
$('build').onclick=()=>$('reviewFile').checked?openPrint(true):commitFile();
async function commitFile(previewToken='',pairable=false){
 if(previewToken&&(printJob?.token!==previewToken||!$('printBox').open||current?.id!==fileProof?.b.id))return;
 const b=current,d=Object.fromEntries(new FormData($('options')));d.quality=+d.quality;d.marks=previewToken&&pairable?fileProof?.marks:{};d.previewToken=previewToken;
 $('build').disabled=true;
 try{await api(link('build/'+b.id,b.id),d);await refresh();return true}finally{if(current)buildInfo()}
};
window.addEventListener('DOMContentLoaded',()=>setMode('sfw'));
setInterval(()=>{if(!document.hidden&&books.some(busy))refresh()},1800);
setInterval(()=>{if(!document.hidden&&roots.length>1&&!books.some(busy))refresh()},15000);
window.onfocus=()=>refresh();

let pdfGuesses=new Map();
async function previewPDFs(list){
 const pdf=list.filter(f=>/\.pdf$/i.test(f.name));
 $('pdfOptions').hidden=!pdf.length;
 $('pdfMode').value='auto';$('importSeries').disabled=false;
 $('pdfMode').parentElement.hidden=pdf.length!==list.length;
 $('pdfMode').querySelector('[value=parts]').disabled=pdf.length<2;
 $('pdfVolumeLabel').hidden=true;$('pdfList').replaceChildren();
 if(!pdf.length)return;
 $('pdfHint').textContent='正在识别文件名…';
 const r=await api('pdf-names',{names:pdf.map(f=>f.name)});
 if(list!==files)return;
 pdfGuesses=new Map(pdf.map((f,j)=>[f,r.rows[j]]));drawPDFs()
}
function drawPDFs(){
 for(const f of files)if(scans.has(f))$('scanRows').append(scans.get(f).row);
 if($('pdfOptions').hidden)return;
 const parts=$('pdfMode').value==='parts',apart=$('pdfMode').value==='apart';
 $('pdfVolumeLabel').hidden=!parts;$('importSeries').disabled=apart;
 $('pdfHint').textContent=parts?'按下列顺序归入同一分册，可用箭头调序。':apart?'每个文件保留独立封面和进度。':'文件名预判如下。导入时还会读取 PDF 内嵌书名和书签。';
 $('pdfList').replaceChildren();
 files.forEach((f,index)=>{
  const guess=pdfGuesses.get(f);if(!guess)return;
  const row=node('div','row pdfRow'),name=node('span','',f.name);name.title=f.name;
  const work=$('importSeries').value.trim()||(!parts&&guess.series)||'未指定';
  const volume=parts?$('pdfVolume').value.trim():guess.volume;
  const part=parts?index+1:guess.part;
  row.append(name,node('small','spacer',apart?'独立':!parts&&work==='未指定'?'待确认':[work,volume,part?(!parts&&guess.partName||'第 '+part+' 段'):''].filter(Boolean).join(' · ')));
  if(parts)for(const delta of [-1,1]){
   const btn=node('button','plain',delta<0?'↑':'↓'),to=index+delta;
   btn.disabled=to<0||to>=files.length;btn.ariaLabel=(delta<0?'上移 ':'下移 ')+f.name;
   btn.onclick=()=>{[files[index],files[to]]=[files[to],files[index]];drawPDFs()};row.append(btn)
  }
  $('pdfList').append(row)
 })
}
$('pdfMode').onchange=()=>{
 if($('pdfMode').value==='parts'){
  const guesses=new Set([...pdfGuesses.values()].map(x=>x.series).filter(Boolean));
  if(guesses.size===1&&!$('importSeries').value)$('importSeries').value=[...guesses][0];
  files.sort((a,b)=>a.name.localeCompare(b.name,'zh-CN',{numeric:true}))
 }
 drawPDFs()
};
$('importSeries').oninput=$('pdfVolume').oninput=drawPDFs;
