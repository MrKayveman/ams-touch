const fs=require('fs'),vm=require('vm'),assert=require('assert');
class Element {
 constructor(tag='div'){this.tagName=tag;this.children=[];this.style={};this.attributes={};this.value='';this.checked=false;this.hidden=false;this.disabled=false;this._text='';}
 set textContent(v){this._text=v;this.children=[];if(this.tagName==='select')this.value='';}
 get textContent(){return this._text+this.children.map(x=>x.textContent).join('');}
 appendChild(e){this.children.push(e);if(this.tagName==='select'&&this.children.length===1)this.value=e.value;return e;}
 get options(){return this.children;}
 setAttribute(k,v){this.attributes[k]=v;}
 getElementsByTagName(t){return this.children.filter(x=>x.tagName===t);}
 scrollIntoView(){}
}
const html=fs.readFileSync('ams_touch/static/index.html','utf8'),elements={};
for(const m of html.matchAll(/<([a-z]+)[^>]*\bid="([^"]+)"[^>]*>/g)){elements[m[2]]=new Element(m[1]);elements[m[2]].hidden=/\bhidden\b/.test(m[0]);}
const $=id=>elements[id],slots=[{slot:'A1',profile:'INLAND PLA White',color:'#FFFFFFFF'},{slot:'A2',profile:'INLAND PLA Gold',color:'#FFD700FF'}],catalog=slots.map(s=>({manufacturer:'INLAND',profile:s.profile,color:s.color.slice(0,7),source:'profile-name'})).concat([{manufacturer:'Bambu Lab',profile:'Bambu ABS',color:null,source:'needs-color'}]);
let posts=[],discard=false;
class XHR{open(m,u){this.method=m;this.url=u;}setRequestHeader(){}send(body){let result=this.url==='/api/catalog'?catalog:this.url==='/api/state'?{slots,job:{state:'idle',message:'Ready'},catalog:{last_sync:"2026-01-01T00:00:00Z"},csrf:'test'}:{accepted:true};if(this.method==='POST')posts.push(JSON.parse(body));this.status=this.method==='POST'?202:200;this.responseText=JSON.stringify(result);this.readyState=4;this.onreadystatechange();}}
const ctx={document:{getElementById:$,createElement:t=>new Element(t),body:{className:'view-lite'}},window:{innerWidth:800,confirm:()=>discard},XMLHttpRequest:XHR,setTimeout:()=>{},console};
vm.runInNewContext(fs.readFileSync('ams_touch/static/app.js','utf8'),ctx);
$('slots').children[0].onclick();assert.equal($('workspace').className,'editing');assert.equal($('hex').value,'#FFFFFF');assert.equal($('paneMaterial').hidden,false);assert.equal($('slots').children[0].attributes['aria-pressed'],'true');
assert.equal($('brandPanel').hidden,false);assert.equal($('profilePanel').hidden,true);assert.equal($('brandChoices').children.length,2);$('brandChoices').children[1].onclick();assert.equal($('profileChoices').children.length,1);assert.equal($('draftProfile').textContent,'Selected: INLAND PLA White');$('profileChoices').children[0].onclick();assert.equal($('paneColor').hidden,false);assert.equal($('colorProfile').textContent,'Bambu ABS');assert.equal($('hex').value,'#FFFFFF');$('tabMaterial').onclick();$('backBrands').onclick();$('brandChoices').children[0].onclick();$('profileChoices').children[0].onclick();assert.equal($('colorProfile').textContent,'INLAND PLA White');$('tabMaterial').onclick();$('backBrands').onclick();assert.equal($('brandPanel').hidden,false);$('filter').value='Bambu ABS';$('filter').oninput();assert.equal($('profileChoices').children.length,1);$('filter').value='';$('filter').oninput();assert.equal($('brandPanel').hidden,false);$('brandChoices').children[0].onclick();$('profileChoices').children[1].onclick();assert.equal($('paneColor').hidden,false);assert.equal($('hex').value,'#FFD700');
$('slots').children[1].onclick();assert.equal($('slotTitle').textContent,'Edit Slot 1'); // discard declined
$('palette').children.find(b=>b.textContent==='Brown').onclick();assert.equal($('hex').value,'#8B4513');$('nextReview').onclick();assert.equal($('paneReview').hidden,false);assert.equal($('apply').disabled,true);assert.equal($('reviewProfile').textContent,'INLAND PLA Gold');
$('confirm').checked=true;$('confirm').onchange();assert.equal($('apply').disabled,false);$('tabColor').onclick();$('auto').onclick();assert.equal($('hex').value,'#FFD700');$('nextReview').onclick();assert.equal($('apply').disabled,true);
$('tabMaterial').onclick();$('backBrands').onclick();$('brandChoices').children[1].onclick();assert.equal($('draftProfile').textContent,'Selected: INLAND PLA Gold');$('tabReview').onclick();$('confirm').checked=true;$('confirm').onchange();$('apply').onclick();assert.equal(posts.length,1);assert.equal(posts[0].profile,'INLAND PLA Gold');assert.equal(posts[0].color,'#FFD700');assert.equal(posts[0].expected.profile,'INLAND PLA White');assert.equal($('editor').hidden,true);
console.log('Touch navigation: selection, discard, palette, review, confirmation reset and guarded submission passed');
