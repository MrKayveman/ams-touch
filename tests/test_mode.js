const fs=require('fs'),vm=require('vm'),assert=require('assert');
const src=fs.readFileSync('ams_touch/static/mode.js','utf8');
const ctx={};vm.createContext(ctx);vm.runInContext(src,ctx);
const choose=ctx.AMSChooseMode;
const desktop={ua:'Mozilla/5.0 (Windows NT 10.0; Win64; x64)',width:1920,modern:true,cores:8,memory:8};
const cases=[['auto',desktop,'enhanced'],['auto',{...desktop,ua:'Mozilla/5.0 (X11; Linux armv7l)'},'lite'],['auto',{...desktop,ua:'Mozilla/5.0 (X11; Linux aarch64)'},'lite'],['auto',{...desktop,modern:false},'lite'],['auto',{...desktop,cores:2},'lite'],['auto',{...desktop,memory:2},'lite'],['auto',{...desktop,saveData:true},'lite'],['auto',{...desktop,width:800},'lite'],['auto',{...desktop,ua:'Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7)'},'enhanced'],['auto',{...desktop,ua:'unknown'},'lite'],['lite',desktop,'lite'],['enhanced',{...desktop,modern:false},'enhanced']];
cases.forEach(([pref,cap,want])=>assert.equal(choose(pref,cap),want));
function fixture(ua,saved,savedLayout){const added=[],storage={};const picker={},hint={},layoutPicker={};const document={body:{className:'view-lite'},documentElement:{clientWidth:1200},getElementById:id=>id==='viewMode'?picker:id==='displayLayout'?layoutPicker:hint,createElement:()=>({}),head:{appendChild:x=>added.push(x)}};const win={document,navigator:{userAgent:ua,hardwareConcurrency:8},innerWidth:1200,CSS:{supports:()=>true},localStorage:{getItem:k=>k==='ams-touch-view'?saved:savedLayout,setItem:(k,v)=>storage[k]=v},addEventListener:()=>{}};vm.runInNewContext(src,{window:win});return{added,storage,picker,layoutPicker,document};}
let f=fixture('X11; Linux armv7l',null);assert.equal(f.added.length,0);assert.equal(f.document.body.className,'view-lite');f.picker.value='enhanced';f.picker.onchange();assert.equal(f.added[0].href,'/enhanced.css');assert.equal(f.storage['ams-touch-view'],'enhanced');f.picker.value='lite';f.picker.onchange();assert.equal(f.added[0].disabled,true);assert.equal(f.added.length,1);
f=fixture(desktop.ua,'lite');assert.equal(f.added.length,0);assert.equal(f.picker.value,'lite');
f=fixture(desktop.ua,null);assert.equal(f.added.length,1);assert.equal(f.document.body.className,'view-enhanced');
console.log('Adaptive interface: 12 policy cases and 3 DOM scenarios passed');

f=fixture('X11; Linux armv7l','lite','compact');assert.equal(f.document.body.className,'view-lite layout-compact');assert.equal(f.added.length,0);assert.equal(f.layoutPicker.value,'compact');f.picker.value='enhanced';f.picker.onchange();assert.equal(f.document.body.className,'view-enhanced layout-compact');f.layoutPicker.value='standard';f.layoutPicker.onchange();assert.equal(f.document.body.className,'view-enhanced');assert.equal(f.storage['ams-touch-layout'],'standard');
f=fixture(desktop.ua,null,null);assert.equal(f.document.body.className,'view-enhanced');assert.equal(f.layoutPicker.value,'standard');f.layoutPicker.value='compact';f.layoutPicker.onchange();assert.equal(f.storage['ams-touch-layout'],'compact');assert.equal(f.document.body.className,'view-enhanced layout-compact');
console.log('Display layout: independent saved preference, mode switching and default isolation passed');
