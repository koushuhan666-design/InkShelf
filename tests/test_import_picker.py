"""Exercise Windows host focus ordering without a system file chooser."""
from fixture import *
import subprocess
src=(t.ROOT/'shelf.js').read_text(encoding='utf-8')
handlers=src[src.index('let importPicker='):src.index('document.ondragover=')]
test="""
const assert=require('node:assert/strict');
let mode='nsfw',rev=1,uploading=false,files=[],accepted=[],hidden=false;
const window={},document={documentElement:{classList:{
 add(){hidden=true},remove(){hidden=false}
}}};
const input=id=>({id,cloneNode(){return input(id)},replaceWith(v){ui[id]=v},click(){}});
const ui={files:input('files'),pageDirectory:input('pageDirectory'),pick:{},pickDirectory:{},
          importMode:{value:mode},importBox:{open:true},add:{}};
const $=id=>ui[id];
function clearCovers(){}
function beginImport(){}
function hidePrivate(){
 if(mode==='nsfw'||ui.importMode.value==='nsfw'){
  rev++;mode='sfw';ui.importBox.open=false;endImportPicker();clearPickHandlers()
 }
}
function accept(list){accepted.push([ui.importMode.value,...list])}
"""+handlers+"""
const focus=window.inkWindowFocus;
const select=(el,file)=>{el.files=[file];el.onchange?.()};
for(const folder of [false,true]){
 for(const first of [false,true]){
  mode='nsfw';ui.importMode.value=mode;ui.importBox.open=true;
  (folder?ui.pickDirectory:ui.pick).onclick();
  const el=folder?ui.pageDirectory:ui.files;
  focus(false);assert(hidden&&ui.importBox.open);
  if(first)focus(true);
  select(el,'comic');assert.equal(hidden,!first);
  focus(true);assert(!hidden&&ui.importBox.open);
  assert.deepEqual(accepted.pop(),['nsfw','comic']);
  focus(false);assert(!ui.importBox.open&&mode==='sfw')
 }
}
ui.importBox.open=true;ui.pick.onclick();focus(false);ui.files.oncancel();focus(true);
assert(!hidden&&ui.importBox.open&&!accepted.length);
ui.pick.onclick();const late=ui.files;focus(false);hidePrivate();focus(true);
ui.importBox.open=true;ui.importMode.value='sfw';select(late,'late');assert(!accepted.length);
ui.pick.onclick();focus(false);select(ui.files,'normal');focus(true);
assert.deepEqual(accepted,[['sfw','normal']]);
"""
subprocess.run(['node','-e',test],check=True)
print('PASS Windows import picker event order, cancellation and stale selection')
