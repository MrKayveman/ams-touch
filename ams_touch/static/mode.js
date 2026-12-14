/* Client-side capability policy. ES5, no UA Client Hints or architecture promises. */
(function(root){'use strict';
function choose(pref,cap){
    if(pref==='lite'||pref==='enhanced')return pref;
    if(!cap.modern||cap.saveData||cap.width<900||cap.memory>0&&cap.memory<=2||cap.cores>0&&cap.cores<=2)return 'lite';
    if(/\b(?:armv[5-8]l?|armhf|armel|arm|aarch64|arm64)\b|Android|iPhone|iPad|iPod|Mobile/i.test(cap.ua))return 'lite';
    if(!/Windows|Macintosh|X11|Linux.*(?:x86_64|i[3-6]86)|CrOS.*x86/i.test(cap.ua))return 'lite';
    return 'enhanced';
}
root.AMSChooseMode=choose;
if(!root.document)return;
var d=root.document,n=root.navigator||{}, picker=d.getElementById('viewMode'), hint=d.getElementById('viewHint'), preference='auto', sheet=null, layoutPicker=d.getElementById('displayLayout'), layout='standard';
try{var saved=root.localStorage.getItem('ams-touch-view');if(saved==='lite'||saved==='enhanced')preference=saved;}catch(e){}
try{if(root.localStorage.getItem('ams-touch-layout')==='compact')layout='compact';}catch(e){}
function capabilities(){return {ua:n.userAgent||'',width:root.innerWidth||d.documentElement.clientWidth||0,modern:!!(root.CSS&&root.CSS.supports&&root.CSS.supports('display','grid')&&root.CSS.supports('color','var(--x)')),saveData:!!(n.connection&&n.connection.saveData),memory:n.deviceMemory||0,cores:n.hardwareConcurrency||0};}
function apply(){var mode=choose(preference,capabilities());d.body.className='view-'+mode+(layout==='compact'?' layout-compact':'');hint.textContent=mode==='enhanced'?'Enhanced dashboard':'Lite dashboard';
if(mode==='enhanced'&&!sheet){sheet=d.createElement('link');sheet.rel='stylesheet';sheet.href='/enhanced.css';d.head.appendChild(sheet);}if(sheet)sheet.disabled=mode!=='enhanced';}
picker.value=preference;picker.onchange=function(){preference=picker.value;try{root.localStorage.setItem('ams-touch-view',preference);}catch(e){}apply();};
if(layoutPicker){layoutPicker.value=layout;layoutPicker.onchange=function(){layout=layoutPicker.value==='compact'?'compact':'standard';try{root.localStorage.setItem('ams-touch-layout',layout);}catch(e){}apply();};}
var timeout;root.addEventListener('resize',function(){if(preference==='auto'){root.clearTimeout(timeout);timeout=root.setTimeout(apply,150);}});apply();
}(typeof window==='undefined'?this:window));
