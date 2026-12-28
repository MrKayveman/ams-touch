'use strict';
const fs=require('fs'),vm=require('vm'),assert=require('assert');
const html=fs.readFileSync('ams_touch/static/settings.html','utf8');
const source=fs.readFileSync('ams_touch/static/settings.js','utf8');
const response=(body,status=200)=>({ok:status>=200&&status<300,status,json:async()=>body});
const original={csrf:'old-instance',configured:false,studio_url:'https://studio:3001/api/pelorus',
 studio_user:'user',studio_verify:true,temperature_unit:'C',auto_read:true,mqtt_enabled:false,
 printer_host:'',printer_serial:'',studio_password_set:false,printer_code_set:false,leaf_ready:false};
function harness(post,state){
 const elements={},calls=[],navigations=[];
 let now=0;
 for(const m of html.matchAll(/<([a-z]+)[^>]*\bid="([^"]+)"[^>]*>/g)){
   elements[m[2]]={value:'',checked:false,hidden:/\bhidden\b/.test(m[0]),disabled:false,
     listeners:{},focus(){this.focused=true;},addEventListener(k,v){this.listeners[k]=v;}};
 }
 const ctx=vm.createContext({
   document:{getElementById:id=>elements[id]},
   window:{location:{replace:url=>navigations.push(url)}},
   Date:{now:()=>now},AbortController,
   setTimeout:(f,ms)=>setImmediate(()=>{now+=ms;f();}),clearTimeout:clearImmediate,
   fetch:async (url,opts)=>{
     calls.push([url,opts]);
     if(url==='/api/settings'&&opts.method==='POST')return post(opts);
     if(url==='/api/settings')return response(original);
     assert.equal(url,'/api/state');return state();
   }
 });
 vm.runInContext(source,ctx);
 return {elements,calls,navigations,submit:()=>elements.settingsForm.listeners.submit({preventDefault(){}}),
   retry:()=>elements.loadingRetry.listeners.click(),
   count:method=>calls.filter(([url,opts])=>url==='/api/settings'&&opts.method===method).length};
}
const tick=()=>new Promise(resolve=>setImmediate(resolve));
const ready=csrf=>response({csrf,settings_required:false});
(async()=>{
 // In-progress verification, then wait for the new server (not old csrf,
 // temporary network failure or an unconfigured new server).
 let resolvePost;
 const post=new Promise(resolve=>{resolvePost=resolve;});
 const replies=[()=>ready('old-instance'),()=>{throw Error('reloading');},
   ()=>response({csrf:'new-instance',settings_required:true}),()=>ready('new-instance')];
 const h=harness(()=>post,()=>replies.shift()());
 await tick();
 assert.equal(h.elements.settingsForm.hidden,false);
 const saving=h.submit();
 assert.equal(h.elements.loadingScreen.hidden,false);
 assert.equal(h.elements.settingsMain.hidden,true);
 assert.equal(h.elements.loadingSpinner.hidden,false);
 assert.equal(h.elements.saveSettings.disabled,true);
 assert.deepEqual(h.navigations,[]);
 await h.submit(); // duplicate submit is blocked
 assert.equal(h.count('POST'),1);
 resolvePost(response({saved:true}));
 await saving;
 assert.equal(h.calls.filter(([url])=>url==='/api/state').length,4);
 assert.deepEqual(h.navigations,['/']);
 assert.equal(h.elements.studioPassword.value,'');
 assert.equal(h.elements.printerCode.value,'');
 assert.equal(h.elements.saveSettings.disabled,true);

 // Validation error stays on Settings and does not try to navigate.
 const bad=harness(()=>response({error:'Studio credentials are incorrect.'},400),()=>{throw Error('unexpected poll');});
 await tick();bad.elements.studioPassword.value='test-secret';
 await bad.submit();
 assert.equal(bad.elements.loadingScreen.hidden,true);
 assert.equal(bad.elements.settingsMain.hidden,false);
 assert.equal(bad.elements.settingsStatus.textContent,'Studio credentials are incorrect.');
 assert.equal(bad.elements.settingsStatus.focused,true);
 assert.equal(bad.elements.studioPassword.value,'test-secret');
 assert.equal(bad.elements.saveSettings.disabled,false);
 assert.deepEqual(bad.navigations,[]);

 // A bounded wait leaves a usable read-only retry without repeating the POST.
 let newer=false;
 const slow=harness(()=>response({saved:true}),()=>ready(newer?'new-instance':'old-instance'));
 await tick();await slow.submit();
 assert.equal(slow.elements.loadingRetry.hidden,false);
 assert.equal(slow.elements.loadingLinks.hidden,false);
 assert.equal(slow.elements.loadingSpinner.hidden,true);
 assert.deepEqual(slow.navigations,[]);
 assert.equal(slow.count('POST'),1);
 newer=true;await slow.retry();
 assert.deepEqual(slow.navigations,['/']);
 assert.equal(slow.count('POST'),1);

 // A hanging state request is bounded too.
 const hung=harness(()=>response({saved:true}),()=>new Promise(()=>{}));
 await tick();await hung.submit();
 assert.equal(hung.elements.loadingRetry.hidden,false);
 assert.equal(hung.count('POST'),1);

 // A lost save response never sends an automatic duplicate or claims success.
 const lost=harness(()=>{throw Error('lost response');},()=>{throw Error('unexpected poll');});
 await tick();await lost.submit();await lost.submit();
 assert.equal(lost.elements.loadingLinks.hidden,false);
 assert.equal(lost.elements.loadingRetry.hidden,true);
 assert.equal(lost.elements.saveSettings.disabled,true);
 assert.match(lost.elements.loadingMessage.textContent,/Unable to confirm the save/);
 assert.equal(lost.count('POST'),1);
 assert.deepEqual(lost.navigations,[]);
 console.log('Settings UI: verification loading, new-instance redirect, validation, bounded reconnection, retry and ambiguous save passed');
})().catch(error=>{console.error(error);process.exitCode=1;});
