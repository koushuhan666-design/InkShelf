'use strict';
const $=i=>document.getElementById(i), node=(tag,cls='',text='')=>{const n=document.createElement(tag);n.className=cls;n.textContent=text;return n};
const icons={queue:'M4 6h1m4 0h11M4 12h1m4 0h11M4 18h1m4 0h11',shelves:'M4 4v16m4-16v16m4-16v16m3-15 5 14',moon:'M20.7 14A9 9 0 0 1 10 3.3 9 9 0 1 0 20.7 14Z',sun:'M16 12a4 4 0 1 1-8 0 4 4 0 0 1 8 0M12 2v2m0 16v2M2 12h2m16 0h2M5 5l1.5 1.5m11 11L19 19M5 19l1.5-1.5m11-11L19 5',gear:'M9.5 3 10 1.8h4L14.5 4l2 .9 2.1-1.1 2.6 2.8-1.1 2.1.8 1.9 2.1.6v3.3l-2.2.6-.8 1.8 1 2-2.7 2.5-2-1-1.8.7-.6 1.7h-3.8l-.6-2-1.9-.9-2 1-2.6-2.7 1-1.9-.8-2L1 14v-3.5L3.2 10l.8-2-1-2 2.7-2.3 2 1 1.8-.7zM15.5 12a3.5 3.5 0 1 1-7 0 3.5 3.5 0 0 1 7 0',mail:'M3 5h18v14H3zM3 6l9 7 9-7',check:'M4 12l5 5L20 6',history:'M3 5v5h5M3.3 10a9 9 0 1 1 1.6 7M12 7v5l3.5 2',drive:'M5 4h14l3 11v5H2v-5zM2 15h20M6 17.5h1m3 0h1',shield:'M12 2 3 6v5q0 7 9 11 9-4 9-11V6zM8 12l3 3 5-6',eyeoff:'M3 3l18 18M4 6Q2 8 1 12q5 10 15 7M8 5q10-3 15 7l-3 4M9 9a4 4 0 005 6',eye:'M1 12Q12-5 23 12 12 29 1 12zM16 12a4 4 0 11-8 0 4 4 0 018 0',plus:'M12 4v16M4 12h16',search:'M18 10a8 8 0 11-16 0 8 8 0 0116 0M16 16l6 6',sort:'M2 6h13M2 12h9M2 18h6M19 4v16m-4-4 4 4 4-4',folder:'M2 6q0-2 2-2h5l3 3h9q1 0 1 2v10H2zM2 10h20',more:'M4 12h.5m7.5 0h.5m7 0h.5'};
function icon(name){const i=node('i');i.innerHTML='<svg viewBox="0 0 24 24" aria-hidden="true" fill="none" stroke="currentColor" stroke-width="'+(name==='more'?3.5:1.7)+'" stroke-linecap="round" stroke-linejoin="round"><path d="'+icons[name]+'"/></svg>';return i}
document.querySelectorAll('[data-icon]').forEach(i=>i.replaceWith(icon(i.dataset.icon)));
let mode='sfw',byName=false,books=[],roots=[],demos=true,editing=null,files=[],chosenPath='',tokens={},rev=0,refreshId=0,timer,uploading=false,detailNonce=0;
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
const themeButton=$('themeSwitch'),themeMode=$('themeMode');
const systemTheme=matchMedia('(prefers-color-scheme: dark)');
let appearance=document.documentElement.dataset.theme||'system';
function showTheme(){
 const dark=appearance==='system'?systemTheme.matches:appearance==='dark';
 document.documentElement.dataset.theme=dark?'dark':'light';
 themeMode.value=appearance;
 themeButton.replaceChildren(icon(dark?'sun':'moon'));
 themeButton.setAttribute('aria-pressed',String(dark));
 themeButton.title=(appearance==='system'?'跟随系统 · ':'')+(dark?'切换到浅色模式':'切换到深色模式')
}
showTheme();
systemTheme.addEventListener('change',()=>{if(appearance==='system')showTheme()});
async function saveTheme(theme){
 const before=appearance;
 themeMode.disabled=themeButton.disabled=true;
 appearance=theme;showTheme();
 try{await api('appearance',{theme})}
 catch(e){appearance=before;showTheme();notify('外观保存失败，请重试')}
 finally{themeMode.disabled=themeButton.disabled=false}
}
themeButton.onclick=()=>saveTheme(document.documentElement.dataset.theme==='dark'?'light':'dark');
themeMode.onchange=()=>saveTheme(themeMode.value);
$('viewLibraryKey').onclick=()=>{
 if($('preferenceBox').open)native('keySheet')
};
function link(path,i){return path+(tokens[i]?'?token='+tokens[i]:'')}
function conceal(){
 const prev=tokens;tokens={};detailNonce++;
 if(Object.keys(prev).length)api('lock',prev).catch(()=>{});
 clearCovers()
}
function setMode(m){
 if(uploading&&m!=='sfw')return;
 endImportPicker();clearPickHandlers();
 closeQuick();discardLookups();closeHistory();workList=[];clearCovers();chosenEpisodes.clear();workId=null;$('home').hidden=false;$('workView').hidden=true;$('workArt').replaceChildren();$('episodes').replaceChildren();$('removedList').replaceChildren();rev++;conceal();document.querySelectorAll('dialog[open]').forEach(b=>b.close());
 $('workNames').replaceChildren();renderRemovedWorks([]);
 $('workTitle').textContent=$('author').textContent=$('summary').textContent=$('crumb').textContent='';
 $('grid').replaceChildren();$('toast').hidden=true;books=[];mode=m;clearQueue();updateQueue();$('search').value='';files=[];
 const toggle=$('privacy');
 toggle.replaceChildren(icon(m==='sfw'?'shelves':'eyeoff'));
 toggle.setAttribute('aria-pressed',String(m==='nsfw'));
 toggle.title=m==='sfw'?'切换书架':'返回普通书架';
 $('title').textContent='我的书架';$('number').textContent='';$('hint').textContent='';
 $('alert').hidden=true;refresh();
}
$('privacy').onclick=()=>setMode(mode==='sfw'?'nsfw':'sfw');
function hidePrivate(){
 if(mode==='nsfw'&&$('printBox').open){pauseWorkbench();return}
 if(mode==='nsfw'||($('importBox').open&&$('importMode').value==='nsfw'))setMode('sfw');
}
window.hidePrivate=hidePrivate;
document.addEventListener('visibilitychange',()=>{if(document.hidden&&mode==='nsfw'&&!$('importBox').open&&!$('locations').open)hidePrivate()});
window.addEventListener('pagehide',()=>{clearCovers();conceal();$('grid').replaceChildren()});
window.addEventListener('keydown',e=>{
 if(e.defaultPrevented||$('reader').open||$('printBox').open||$('episodes').querySelector('.inlineRename'))return;
 if(e.key==='Escape'&&!$('recentPanel').hidden){closeHistory();$('recentBtn').focus();return}
 if(e.key==='Escape'&&!document.querySelector('dialog[open]')){if(workId)leaveWork();else if(mode==='nsfw')hidePrivate()}

});
let workflow={};
async function refresh(){
 const seq=++refreshId;
 let v=await api('books?mode='+mode);if(seq!==refreshId)return;
 const changed=JSON.stringify([v.books,v.locations,v.demos])!==JSON.stringify([books,roots,demos]);
 renderRemovedWorks(v.removed||[]);
 workflow=v.defaults||workflow;
 if(!changing)readerVersion=v.readerVersion||'made';
 books=v.books;roots=v.locations;demos=v.demos;autoQueries=v.autoQueries||autoQueries;autoAI=v.autoAI||autoAI;showLookupState(v.visionEnabled,v.visionProvider,v.visionBase);activeAI.manualAI=!!v.manualAI;
 if(changed||(!workId&&!$('grid').children.length))draw();
 processImports();
 if($('importBox').open)showDest()
}
function draw(){
 const r=active();if(!r)return;
 $('current').textContent='新书保存至　'+label(r)+(r.online?'':' · 离线');$('current').title=r.path;
 $('samples').textContent=demos?'隐藏样书':'显示样书';
 $('hint').textContent=mode==='nsfw'?'悬停查看封面，移开立即模糊。点击封面进入目录。按 Esc 返回普通书架。':demos?'内置样书可体验选章和续读。':'';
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
$('change').onclick=$('importChange').onclick=locations;
$('choose').onclick=()=>native('choose');
window.receiveFolder=path=>{if(!$('locations').open)return;chosenPath=path;$('path').textContent=path;$('pickConfirm').hidden=false;$('pickConfirm').scrollIntoView({block:'nearest'})};
$('cancelPick').onclick=()=>$('pickConfirm').hidden=true;
$('confirmPick').onclick=async()=>{if(!chosenPath)return;await api('location',{path:chosenPath});chosenPath='';await locations()};
$('clean').onclick=async()=>{if(confirm('仅清理去纹缓存？原稿和成品会保留。')){await api('clear',{});await locations()}};
let scans=new Map(),scanReady=false;
function resetScan(){
 $('skippedPages').textContent='';scans.clear();scanReady=false;$('scanBox').hidden=true;$('scanRows').replaceChildren();$('scanHelp').textContent='';
}
$('importBox').addEventListener('close',()=>{if(!$('importBox').open){endImportPicker();clearPickHandlers();files=[];$('files').value='';resetScan()}});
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
 $('scanHelp').textContent=error||(files.some(f=>pageLabels.has(f))?'按文件名数字排序，图片原样保存为 CBZ。请核对书名、顺序和章节。':files.length>1?'属于同一部漫画时，填写上方作品名。重复版本会合并。':'请核对章节数，再点下方导入。');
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
   const labels=pageLabels.get(f);
   if(labels){
    const order=node('details','imageOrder');
    order.append(node('summary','','查看 '+labels.length+' 张图片的顺序'));
    order.ontoggle=()=>{
     if(order.open&&order.children.length===1){
      const ol=node('ol');for(const text of labels)ol.append(node('li','',text));order.append(ol)
     }
    };
    row.append(order)
   }
   const sel=r.select=node('select'),input=r.input=node('input');
   sel.ariaLabel='章节识别 · '+f.name;
   if(r.starts.length>1)sel.add(new Option('按目录分为 '+r.starts.length+' 章','auto'));
   sel.add(new Option(r.starts.length>1?'整个文件算 1 章':labels?'全部图片算 1 章':'未检测到分章 · 算 1 章','whole'));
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
 endImportPicker();clearPickHandlers();
 clearCovers();
 $('pdfOptions').hidden=true;$('pdfMode').value='auto';$('pdfVolume').value='';$('importSeries').disabled=false;
 resetScan();files=[];$('files').value='';$('importName').value='';$('importSeries').value=activeWork()?.name||'';$('single').hidden=true;
 $('pick').querySelector('b').textContent='选择或拖入漫画';$('importMode').value=mode;$('importSeries').setAttribute('list','workNames');updateImportQuery();
 showDest();modal('importBox')
}
// Keep loose pages together. A synthetic CBZ follows the same scan, duplicate,
// encrypted storage and export paths as a CBZ supplied by the user.
const pageExt=/\.(?:jpe?g|png|webp|bmp|gif|tiff?)$/i;
const bookExt=/\.(?:epub|pdf|zip|cbz)$/i;
const pageLabels=new WeakMap();
const pageOrder=new Intl.Collator('zh-CN',{numeric:true,sensitivity:'base'});
function pageCompare(a,b){
 return pageOrder.compare(a,b)||(a<b?-1:a>b?1:0)
}
const pageCRC=Uint32Array.from({length:256},(_,i)=>{
 for(let k=0;k<8;k++)i=(i>>>1)^((i&1)?0xedb88320:0);
 return i
});
async function pageArchive(groups,title,current){
 // ZIP STORE, fixed date and numbered paths. Stream the CRC in small chunks,
 // then reuse the original File objects without re-encoding their pixels.
 const pieces=[],central=[],encoder=new TextEncoder(),labels=[];
 let offset=0,centralSize=0;
 const total=groups.reduce((n,g)=>n+g.pages.length,0);
 if(total>65534)throw Error('图片过多，请按卷分批导入。');
 for(const [g,group] of groups.entries()){
  const base=group.path.split('/').pop()||'散图';
  const label=/^\d+$/.test(base)?'第 '+base+' 话':base;
  const dir=groups.length===1?'':(g+1)+'/'+label.replace(/[\\/\x00-\x1f]/g,'_').slice(0,100)+'/';
  for(const [n,file] of group.pages.entries()){
   if(!current())return;
   if(!file.size||file.size>256*1024**2)throw Error(file.name+' 为空或超过单图 256 MB 上限。');
   $('importScanSummary').textContent='正在本机整理图片 '+(labels.length+1)+' / '+total;
   let crc=-1;
   for(let pos=0;pos<file.size;pos+=1024*1024){
    const bytes=new Uint8Array(await file.slice(pos,pos+1024*1024).arrayBuffer());
    if(!current())return;
    for(let k=0;k<bytes.length;k++)crc=(crc>>>8)^pageCRC[(crc^bytes[k])&255]
   }
   const name=encoder.encode(dir+String(n+1).padStart(6,'0')+file.name.match(pageExt)[0].toLowerCase());
   const local=new DataView(new ArrayBuffer(30)),entry=new DataView(new ArrayBuffer(46));
   local.setUint32(0,0x04034b50,true);local.setUint16(4,20,true);local.setUint16(6,0x800,true);
   local.setUint16(12,33,true);local.setUint32(14,~crc,true);
   local.setUint32(18,file.size,true);local.setUint32(22,file.size,true);local.setUint16(26,name.length,true);
   entry.setUint32(0,0x02014b50,true);entry.setUint16(4,20,true);
   new Uint8Array(entry.buffer,6,26).set(new Uint8Array(local.buffer,4));
   entry.setUint32(42,offset,true);
   pieces.push(local.buffer,name,file);central.push(entry.buffer,name);
   centralSize+=46+name.length;offset+=30+name.length+file.size;
   labels.push((groups.length>1?group.path+' / ':'')+file.name)
  }
 }
 if(offset+centralSize+128>=4*1024**3)throw Error('合计须小于 4 GB，请按卷分批导入。');
 const end=new DataView(new ArrayBuffer(22)),mark=encoder.encode('InkShelf-Pages-1');
 end.setUint32(0,0x06054b50,true);end.setUint16(8,total,true);end.setUint16(10,total,true);
 end.setUint32(12,centralSize,true);end.setUint32(16,offset,true);end.setUint16(20,mark.length,true);
 const cbz=new File([new Blob(pieces),new Blob(central),end.buffer,mark],title+'.cbz',{type:'application/vnd.comicbook+zip'});
 pageLabels.set(cbz,labels);return cbz
}
function droppedItems(data){
 // Snapshot entries during drop. Chromium returns at most 100 per read.
 const plain=[...data.files],entries=[...(data.items||[])].filter(i=>i.kind==='file').map(i=>i.webkitGetAsEntry?.());
 if(!entries.length||entries.some(e=>!e)||!entries.some(e=>e.isDirectory))return plain;
 return (async()=>{
  const list=[];
  async function walk(e,dir){
   if(e.name.startsWith('.')||e.name==='__MACOSX')return;
   if(e.isFile){
    const file=await new Promise((ok,fail)=>e.file(ok,fail));
    list.push({file,dir});return
   }
   const reader=e.createReader();
   for(;;){
    const batch=await new Promise((ok,fail)=>reader.readEntries(ok,fail));
    if(!batch.length)break;
    for(const child of batch)await walk(child,dir+e.name+'/')
   }
  }
  for(const entry of entries)await walk(entry,'');
  return list
 })()
}
async function accept(input){
 if(uploading)return;
 const pending=files=[];
 const current=()=>files===pending&&$('importBox').open;
 resetScan();$('scanBox').hidden=false;$('pdfOptions').hidden=true;$('single').hidden=true;
 $('pick').querySelector('b').textContent='选择或拖入漫画';
 $('importScanSummary').textContent='正在读取所选文件…';showDest();
 try{
  const selected=await input;
  if(!current())return;
  const groups=new Map(),booksToImport=[];
  let bytes=0,ignored=0;
  for(const item of selected){
   const f=item.file||item,dir=(item.dir??(f.webkitRelativePath||'').split('/').slice(0,-1).join('/')).replace(/\/$/,'');
   if(f.name.startsWith('.')||dir.split('/').some(v=>v.startsWith('.')||v==='__MACOSX'))continue;
   if(pageExt.test(f.name)){
    if(!groups.has(dir))groups.set(dir,[]);
    groups.get(dir).push(f)
   }else if(!dir&&bookExt.test(f.name))booksToImport.push(f);
   else{ignored++;continue}
   if(!f.size)throw Error(f.name+' 是空文件，请重新选择。');
   bytes+=f.size
  }
  if(!booksToImport.length&&!groups.size)throw Error('没有找到可导入的文件。请选择漫画文件，或包含 JPG、PNG、WebP 等图片的文件夹。');
  if(bytes>=4*1024**3)throw Error('合计须小于 4 GB，请分批导入。');
  const byRoot=new Map();
  for(const path of [...groups.keys()].sort(pageCompare)){
   const root=path.split('/')[0],pages=groups.get(path).sort((a,b)=>pageCompare(a.name,b.name));
   if(!byRoot.has(root))byRoot.set(root,[]);
   byRoot.get(root).push({path,pages})
  }
  for(const [root,dirs] of byRoot){
   const fallback=dirs[0].pages[0].name.replace(pageExt,'').replace(/[\s_.-]*\d+$/,'').trim();
   const cbz=await pageArchive(dirs,(root||fallback||'图片漫画').slice(0,100),current);
   if(!current())return;
   booksToImport.push(cbz)
  }
  if(booksToImport.reduce((n,f)=>n+f.size,0)>=4*1024**3)throw Error('合计须小于 4 GB，请分批导入。');
  const list=files=booksToImport;
  $('single').hidden=list.length!==1;$('importName').value=list[0].name.replace(/[.][^.]+$/,'');
  $('pick').querySelector('b').textContent=list.length===1?list[0].name:list.length+' 个文件 · '+size(bytes);
  scanFiles(list);$('skippedPages').textContent=ignored?'已跳过 '+ignored+' 个非图片或不支持的文件。':'';
  previewPDFs(list);showDest()
 }catch(e){
  if(!current())return;
  $('scanBox').classList.add('invalid');
  $('importScanSummary').textContent=e instanceof DOMException?'读取失败，请检查图片权限和网盘连接。':e.message
 }
}
// A WebView2 file/folder dialog deactivates the host just like switching apps.
// Only suspend automatic dismissal for the current native choice. Never suppress
// explicit hiding (Ctrl+R) or let a late result enter another import session.
let importPicker=null;
function clearPickHandlers(){
 for(const id of ['files','pageDirectory']){
  const input=$(id);
  input.onchange=input.oncancel=null;
  input.value=''
 }
}
function endImportPicker(){
 importPicker=null;
 document.documentElement.classList.remove('privatePicker')
}
window.inkWindowFocus=active=>{
 if(active){
  if(importPicker?.away)endImportPicker();
  return
 }
 if(!importPicker||!$('importBox').open){hidePrivate();return}
 importPicker.away=true;
 if(mode==='nsfw'||$('importMode').value==='nsfw'){
  clearCovers();
  document.documentElement.classList.add('privatePicker')
 }
};
function pickImport(id){
 if(uploading||!$('importBox').open)return;
 clearPickHandlers();
 const old=$(id),input=old.cloneNode(false);
 old.replaceWith(input);
 const choice=importPicker={away:false},generation=rev,previous=files,target=$('importMode').value;
 function finish(){
  input.onchange=input.oncancel=null;
  // Selection and activation can arrive in either order. If the window is
  // still inactive, keep the private UI covered until the host returns.
  if(importPicker===choice&&!choice.away)endImportPicker()
 }
 input.oncancel=finish;
 input.onchange=()=>{
  const selected=[...input.files];input.value='';finish();
  if(selected.length&&$(id)===input&&generation===rev&&files===previous&&
     $('importBox').open&&$('importMode').value===target)accept(selected)
 };
 try{input.click()}catch(e){clearPickHandlers();endImportPicker();notify('无法打开文件选择器，请重试或拖入文件。')}
}
$('pickDirectory').onclick=()=>pickImport('pageDirectory');
$('add').onclick=beginImport;$('pick').onclick=()=>pickImport('files');
document.ondragover=e=>{e.preventDefault();if(!document.querySelector('dialog[open]'))document.body.classList.add('drag')};
document.ondragleave=e=>{if(!e.relatedTarget)document.body.classList.remove('drag')};
document.ondrop=e=>{e.preventDefault();document.body.classList.remove('drag');if(uploading||document.querySelector('dialog[open]:not(#importBox)'))return;if(!$('importBox').open)beginImport();accept(droppedItems(e.dataTransfer))};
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
 $('editMode').disabled=!!b.demo;$('editMode').title=b.demo?'内置样书不能更换书架':'';
 $('pdfEdit').hidden=b.format!=='PDF';$('editVolume').value=b.info.volume||'';$('editPart').value=b.info.part||'';
 versionControls(b);editing=b;$('editName').value=b.title;$('editSeries').value=b.series;$('editMode').value=b.private?'nsfw':'sfw';$('forget').disabled=!!b.demo;$('forget').title=b.demo?'内置文件不能单独移出，可从封面菜单删除整部样书':'';modal('editBox')
}
$('save').onclick=async()=>{
 if(!$('pdfEdit').hidden&&!$('editPart').reportValidity())return;
 await api('edit/'+editing.id,{volume:$('editVolume').value,part:$('editPart').value,title:$('editName').value,series:$('editSeries').value,mode:$('editMode').value});
 $('editBox').close();await refresh();notify('已保存至 '+($('editMode').value==='nsfw'?'秘密书架':'普通书架'))
};
$('forget').onclick=async()=>{
 if(!confirm('仅移出当前文件？这会移除文件索引，无法从「已删除作品」恢复。磁盘文件会保留，加密文件和相关合订本可能无法再次打开。请先保留原件和书库备份。'))return;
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
