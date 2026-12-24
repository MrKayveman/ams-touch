const fs=require('fs'),vm=require('vm'),assert=require('assert');
class Element {
 constructor(tag='div'){this.tagName=tag;this.children=[];this.style={};this.attributes={};this.value='';this.checked=false;this.hidden=false;this.disabled=false;this._text='';}
 set textContent(v){this._text=v;this.children=[];}
 get textContent(){return this._text+this.children.map(x=>x.textContent).join('');}
 appendChild(e){this.children.push(e);return e;}
 setAttribute(k,v){this.attributes[k]=v;}
 getElementsByTagName(t){return this.children.filter(x=>x.tagName===t);}
 scrollIntoView(){}
}
const html=fs.readFileSync('ams_touch/static/index.html','utf8');
const src=fs.readFileSync('ams_touch/static/app.js','utf8');
for(const action of ['read','refresh']){
 const elements={};
 for(const m of html.matchAll(/<([a-z]+)[^>]*\bid="([^"]+)"[^>]*>/g)){
  elements[m[2]]=new Element(m[1]);elements[m[2]].hidden=/\bhidden\b/.test(m[0]);
 }
 const $=id=>elements[id],posts=[];
 class XHR{
  open(m,u){this.method=m;this.url=u;} setRequestHeader(){}
  send(body){
   const data=this.url==='/api/catalog'?[{manufacturer:'Bambu Lab',profile:'Bambu PLA Basic',color:'#000000'}]:
    this.url==='/api/state'?{slots:[],job:{state:'idle',message:'Ready'},catalog:{last_sync:'2026-01-01T00:00:00Z'},csrf:'test',printer:{admission:action==='read'?'auto':'manual',status:'live',state:'IDLE',label:'Idle'},temperature_unit:action==='read'?'F':'C',telemetry:action==='read'?{status:'live',humidity_percent:27,temperature_c:34.3,humidity_grade:'D',last_read_at:'2026-12-23T18:43:20Z',field_read_at:{humidity_percent:'2026-12-23T18:43:20Z',humidity_grade:'2026-12-23T18:43:20Z',temperature_c:'2026-12-23T18:43:20Z'}}:{status:'stale',humidity_percent:27,temperature_c:34.3,humidity_grade:'D',last_read_at:'2026-12-23T18:43:20Z'}}:{accepted:true};
   if(this.method==='POST')posts.push(JSON.parse(body));
   this.status=this.method==='POST'?202:200;this.responseText=JSON.stringify(data);
   this.readyState=4;this.onreadystatechange();
  }
 }
 vm.runInNewContext(src,{document:{getElementById:$,createElement:t=>new Element(t)},
  window:{innerWidth:800,confirm:()=>{throw Error('Read/refresh must not open native confirmation');}},
  XMLHttpRequest:XHR,setTimeout:()=>{},console});
 assert.equal($('idleConfirm'),undefined);
 assert.equal($('amsTelemetry').hidden,false);
 assert.equal($('rhValue').textContent,action==='read'?'27% RH':'—');
 assert.equal($('amsTemp').textContent,action==='read'?'93.7 °F':'—');
 assert.equal($('rhGrade').textContent,action==='read'?'D':'');
 assert.equal($('rhGrade').attributes.visibility,action==='read'?'visible':'hidden');
 assert.ok($('telemetryReadAt').textContent.includes(new Date('2026-12-23T18:43:20Z').toLocaleDateString()));
 assert.equal($('read').disabled,false);assert.equal($('refresh').disabled,false);
 $(action).onclick();
 if(action==='refresh'){
  assert.equal(posts.length,0);assert.equal($('manualApproval').hidden,false);
  $('manualCancel').onclick();assert.equal($('manualApproval').hidden,true);
  $(action).onclick();$('manualProceed').onclick();
 }
 assert.deepEqual(posts,[{action,confirmed:true,idle_mode:action==='read'?'auto':'manual'}]);
 assert.equal($(action).disabled,true);
 $(action).onclick();assert.equal(posts.length,1);
}
console.log('Automatic idle and one-shot inline fallback passed');
