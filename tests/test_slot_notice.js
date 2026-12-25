const fs=require('fs'),vm=require('vm'),assert=require('assert');
const html=fs.readFileSync('ams_touch/static/index.html','utf8');
const app=fs.readFileSync('ams_touch/static/app.js','utf8');
class Element {
 constructor(tag='div'){this.tagName=tag;this.children=[];this.style={};this.attributes={};this.value='';this.checked=false;this.hidden=false;this.disabled=false;this._text='';}
 set textContent(v){this._text=v;this.children=[];}
 get textContent(){return this._text+this.children.map(x=>x.textContent).join('');}
 appendChild(e){this.children.push(e);return e;}
 setAttribute(k,v){this.attributes[k]=v;}
 getAttribute(k){return this.attributes[k];}
 getElementsByTagName(t){return this.children.filter(x=>x.tagName===t);}
 scrollIntoView(){}
 focus(){this.focused=true;}
}
for(const scenario of ['running','paused','unknown-mapping','cached','idle']){
 const elements={};for(const m of html.matchAll(/<([a-z]+)[^>]*\bid="([^"]+)"[^>]*>/g)){
  elements[m[2]]=new Element(m[1]);elements[m[2]].hidden=/\bhidden\b/.test(m[0]);
 }
 const $=id=>elements[id],posts=[],slots=Array.from({length:4},(_,i)=>({slot:'A'+(i+1),profile:'INLAND PLA Black',color:'#000000FF'}));
 let printer={admission:scenario==='idle'?'auto':'blocked',status:'live',state:scenario==='idle'?'IDLE':scenario==='paused'?'PAUSE':'RUNNING',label:'Printing',active_slot:'A1',reserved_slots:scenario==='unknown-mapping'?null:['A1','A3']};
 class XHR{
  open(m,u){this.method=m;this.url=u;}setRequestHeader(){}
  send(body){
   if(this.method==='POST')posts.push(JSON.parse(body));
   const data=this.url==='/api/catalog'?[{manufacturer:'INLAND',profile:'INLAND PLA Black',color:'#000000'}]:
    {slots:scenario==='cached'?[]:slots,cached_slots:scenario==='cached'?{slots,saved_at:'2026-12-23T18:43:20Z'}:null,job:{state:'idle',message:'Ready'},catalog:{last_sync:'2026-01-01T00:00:00Z'},csrf:'test',printer};
   this.status=200;this.responseText=JSON.stringify(data);this.readyState=4;this.onreadystatechange();
  }
 }
 const timers=[];
 vm.runInNewContext(app,{document:{getElementById:$,createElement:t=>new Element(t)},window:{innerWidth:800,confirm:()=>{throw Error('No native dialog');}},XMLHttpRequest:XHR,setTimeout:fn=>{timers.push(fn);return timers.length;},clearTimeout:()=>{},console});
 const buttons=$('slots').getElementsByTagName('button');
 assert.equal(buttons.length,4);
 for(let i=0;i<4;i++)assert.equal(buttons[i].children[0].textContent,'Slot '+(i+1));
 assert.equal(buttons[0].disabled,false);
 buttons[0].onclick();
 if(scenario==='idle'){
  assert.equal($('editor').hidden,false);assert.equal($('slotNotice').hidden,true);
  assert.equal($('applyManual').hidden,true);
  assert.equal($('apply').disabled,true);$('apply').onclick();assert.equal(posts.length,0);
  $('tabReview').onclick();assert.equal($('apply').disabled,false);assert.equal($('confirm'),undefined);
  // Losing fresh idle evidence switches to a separate explicit manual action.
  printer={admission:'manual',status:'stale',state:null,label:'Unknown',last_known_state:'IDLE',last_known_label:'Idle',last_read_at:'2026-12-23T18:43:20Z'};
  timers.shift()();
  assert.equal($('printerState').textContent,'Last known: Idle');assert.equal($('printerStale').hidden,false);assert.match($('printerReceipt').textContent,/Last report:/);assert.equal($('applyManual').hidden,false);assert.equal($('applyManual').disabled,false);assert.equal($('apply').hidden,true);assert.equal($('apply').disabled,true);assert.equal($('applyManual').textContent,'Confirm idle & apply');
  $('apply').onclick();assert.equal(posts.length,0);
  // Active print blocks both actions even if review remains open.
  printer={admission:'blocked',status:'live',state:'RUNNING',label:'Printing'};
  timers.shift()();assert.equal($('apply').disabled,true);assert.equal($('applyManual').disabled,true);$('apply').onclick();$('applyManual').onclick();assert.equal(posts.length,0);
  printer={admission:'auto',status:'live',state:'IDLE',label:'Idle'};
  timers.shift()();assert.equal($('printerStale').hidden,true);assert.equal($('applyManual').hidden,true);assert.equal($('confirm'),undefined);
  assert.equal($('apply').disabled,false);$('applyManual').onclick();assert.equal(posts.length,0);$('apply').onclick();
  assert.equal(posts.length,1);assert.equal(posts[0].idle_mode,'auto');assert.equal(posts[0].confirmed,true);
  assert.equal(posts[0].profile,'INLAND PLA Black');
  continue;
 }
 assert.equal($('editor').hidden,true);
 assert.equal($('slotNotice').hidden,false);
 assert.match($('slotNoticeTitle').textContent,/Slot 1/);
 assert.match($('slotNoticeMessage').textContent,/being used or is reserved/);
 assert.equal($('slotNoticeClose').focused,true);
 assert.match($('printerSlots').textContent,/Selected: Slot 1/);
 if(scenario!=='unknown-mapping')assert.match($('printerSlots').textContent,/Job mapping: Slot 1, Slot 3/);
 $('slotNoticeClose').onclick();assert.equal($('slotNotice').hidden,true);assert.equal(buttons[0].focused,true);
 buttons[2].onclick();
 assert.match($('slotNoticeTitle').textContent,/Slot 3/);
 assert.match($('slotNoticeMessage').textContent,scenario==='unknown-mapping'?/cannot verify/:/being used or is reserved/);
 let prevented=false;$('slotNotice').onkeydown({key:'Escape',preventDefault:()=>prevented=true});assert.equal(prevented,true);assert.equal($('slotNotice').hidden,true);
 buttons[1].onclick();assert.match($('slotNoticeMessage').textContent,/cannot verify/);
 assert.equal($('read').disabled,true);assert.equal($('refresh').disabled,true);
 assert.equal(posts.length,0);
 // Ending the print closes stale notices and restores normal interaction.
 printer={admission:'auto',status:'live',state:'IDLE',label:'Idle'};
 timers.shift()();assert.equal($('slotNotice').hidden,true);
 assert.equal($('read').disabled,false);
}
console.log('Slot warning and one-tap verified-idle review, stale/manual fallback, active blocking and keyboard safeguards passed');
