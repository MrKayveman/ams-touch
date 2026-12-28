/* ES5 / XMLHttpRequest: no framework, fetch, modules or build step. */
(function(){'use strict';
var state=null,catalog=[],selected=null,pending=false,lastJob='',pane='Material',brandFilter='',materialFilter='',showAllProfiles=false,showFrequent=false,draftIndex=-1,catalogStamp=null,catalogLoading=false, loadError='', pendingAction='', postNotice='', freshReadRequired=false, freshReadRequested=false, pollVersion=0, pollTimer=null, polling=false, manualAction='', noticeSlot='', startupDashboardToken=null, startupWaitToken=null, startupWaitSince=0, $=function(id){return document.getElementById(id);};
function request(method,url,data,callback){var x=new XMLHttpRequest();x.open(method,url,true);x.timeout=15000;if(method==='POST'){x.setRequestHeader('Content-Type','application/json');x.setRequestHeader('X-AMS-CSRF',state.csrf);}var completed=false;function finish(){if(completed)return;completed=true;var r;try{r=JSON.parse(x.responseText);}catch(e){r={error:'Connection or authentication error'};callback(false,r);return;}callback(x.status>=200&&x.status<300,r);}x.onreadystatechange=function(){if(x.readyState===4)finish();};x.onerror=x.ontimeout=x.onabort=finish;x.send(data?JSON.stringify(data):null);}
function text(el,t){el.textContent=t;}
function slotLabel(slot){return /^A[1-4]$/.test(slot)?'Slot '+slot.slice(1):'Unknown slot';}
function busy(){return pending||!state||!!state.settings_required||!!state.data_diagnostic||state.job.state==='running'||(!needsSetup()&&!ready());}
function needsSetup(){return !!state&&(!state.catalog.last_sync||(state.job.state==='running'&&state.job.initial_setup===true));}
function ready(){return !!state&&!needsSetup()&&catalogStamp===state.catalog.last_sync&&catalog.length>0;}
function loadingScreen(){
if(state&&state.job.startup==='waiting'){if(startupWaitToken!==state.csrf){startupWaitToken=state.csrf;startupWaitSince=Date.now();}if(Date.now()-startupWaitSince>=10000)startupDashboardToken=state.csrf;}
var running=!!state&&state.job.state==='running',action=pending?pendingAction:running?state.job.action:'',startupWaiting=!!state&&state.job.startup==='waiting'&&state.job.state==='idle'&&startupDashboardToken!==state.csrf,startupRead=running&&state.job.startup==='reading',blocked=pending||!state||running||startupWaiting||(!state.data_diagnostic&&!needsSetup()&&!ready());
var title=action==='read'?'Reading AMS information…':action==='refresh'?'Refreshing filament catalog…':action==='assign'?'Applying filament settings…':loadError?'Connection or catalog unavailable':state?'Loading filament catalog…':'Starting AMS-Touch…';
var message=pending?'Submitting confirmed request…':running?state.job.message:loadError||(!state?'Connecting to the application.':'Retrieving filament profiles.');
if(!pending&&(startupWaiting||startupRead)){title='AMS-Touch is starting up…';message=state.job.message;if(startupWaiting&&state.printer){var ps=state.printer.status;message=ps==='connecting'?'Connecting to printer over MQTT…':ps==='disconnected'?'MQTT reconnecting. You can continue to the dashboard.':state.printer.admission==='blocked'?'Printer or AMS is busy. Waiting for verified idle.':message;}}
if(running&&action==='refresh'&&/Reading (?:Slot |A)[1-4]/i.test(message))title='Reading AMS information…';
$('loadingScreen').hidden=!blocked;$('appHeader').hidden=blocked;$('workspace').hidden=blocked;
$('loadingStartupIntro').hidden=!(startupWaiting||startupRead)||pending;$('loadingContinue').hidden=!startupWaiting||pending;$('loadingSpinner').hidden=!!loadError&&!startupWaiting&&!running&&!pending;
if(blocked){if($('loadingTitle').textContent!==title)text($('loadingTitle'),title);if($('loadingMessage').textContent!==message)text($('loadingMessage'),message);var active=running&&!pending&&state.job.total>0;$('loadingStage').hidden=!active;if(active)text($('loadingStage'),'Stage '+state.job.step+' of '+state.job.total);$('loadingRetry').hidden=!loadError||pending||running;}
}
function admission(){return state&&state.printer?state.printer.admission:'manual';}
function controls(){
 loadingScreen();var b=busy(),blocked=b||!ready(),mode=admission(),unavailable=mode==='blocked';
 var dataMessage=state&&state.data_diagnostic,mqttMessage=state&&state.telemetry&&state.telemetry.diagnostic;
 $('dataDiagnostic').hidden=!dataMessage;text($('dataDiagnostic'),dataMessage||'');
 $('mqttDiagnostic').hidden=!mqttMessage||(!needsSetup()&&ready());text($('mqttDiagnostic'),mqttMessage||'');
 if(noticeSlot&&(blocked||!unavailable))closeSlotNotice(false);
 if(b||unavailable||mode==='auto')manualAction='';
 $('manualApproval').hidden=!manualAction;
 text($('availability'),unavailable?'Printer or AMS busy — editing restricted':mode==='auto'?'Printer idle verified by MQTT':'Manual idle verification required');
 // Distinct controls prevent a tap intended for one admission mode
 // from silently becoming a confirmation for another mode.
 $('apply').hidden=mode!=='auto';
 $('applyManual').hidden=mode==='auto';
 text($('applyManual'),unavailable?'Printer busy — apply unavailable':'Confirm idle & apply');
 var firstRunSettings=$('firstRunSettings');if(firstRunSettings)firstRunSettings.hidden=!(state&&state.settings_required);
 $('setup').hidden=!needsSetup();$('workarea').hidden=!ready();
 $('setupRefresh').disabled=b||!needsSetup()||unavailable;
 $('read').disabled=blocked||unavailable;$('refresh').disabled=blocked||unavailable;
 var invalidAssignment=blocked||unavailable||!selected||!chosen()||pane!=='Review'||!/^#[0-9a-f]{6}$/i.test($('hex').value);
 $('apply').disabled=invalidAssignment||mode!=='auto';
 $('applyManual').disabled=invalidAssignment||mode!=='manual';
 var a=$('slots').getElementsByTagName('button');for(var i=0;i<a.length;i++){
  // Busy printer tiles stay tappable only to explain the restriction.
  a[i].disabled=blocked||(!unavailable&&!state.slots.length);
  a[i].setAttribute('aria-haspopup',unavailable?'dialog':'false');
 }
 $('nextColor').disabled=b||!chosen();$('tabColor').disabled=b||!chosen();$('tabReview').disabled=b||!chosen();$('nextReview').disabled=b||!chosen()||!/^#[0-9a-f]{6}$/i.test($('hex').value);
}
function renderPrinter(p){
 p=p||{status:'disabled'};$('printerPanel').hidden=p.status==='disabled';
 var live=p.status==='live', labels={waiting:'Waiting for printer status',stale:'Printer status stale',disconnected:'Printer disconnected',connecting:'Connecting to printer',configuration_error:'MQTT configuration unavailable',connection_rejected:'MQTT connection rejected',subscription_rejected:'MQTT subscription rejected'};
 var historical=!live&&p.status==='stale'&&p.last_known_label&&p.last_read_at;
 text($('printerState'),live?p.label:historical?'Last known: '+p.last_known_label:(labels[p.status]||'Printer status unavailable'));
 $('printerStale').hidden=!historical;
 text($('printerReceipt'),p.last_read_at?(historical?'Last report: ':'Status report: ')+new Date(p.last_read_at).toLocaleString():'');
 var metrics=live&&['RUNNING','PREPARE','PAUSE','FINISH'].indexOf(p.state)!==-1;
 $('printerMetrics').hidden=!metrics;
 var percent=metrics&&typeof p.percent==='number'?p.percent:null;
 text($('printerPercent'),percent===null?'—':percent+'%');
 $('printerProgress').hidden=percent===null;$('printerFill').style.width=(percent===null?0:percent)+'%';
 $('printerProgress').setAttribute('aria-valuenow',percent===null?'':String(percent));
 text($('printerRemaining'),metrics&&typeof p.remaining_minutes==='number'?'~'+p.remaining_minutes+' min remaining':'Remaining time —');
 text($('printerLayers'),metrics&&typeof p.layer==='number'&&typeof p.total_layers==='number'?'Layer '+p.layer+' / '+p.total_layers:'Layers —');
 text($('printerSlots'),live&&['RUNNING','PREPARE','PAUSE'].indexOf(p.state)!==-1?(p.changing?'AMS changing filament · ':'')+(p.active_slot?'Selected: '+slotLabel(p.active_slot)+' · ':'')+(p.reserved_slots?'Job mapping: '+p.reserved_slots.map(slotLabel).join(', ')+' (advisory)':'Job mapping unavailable'):'');
}
function renderTelemetry(t, unit){
$('amsTelemetry').hidden=!t||t.status==='disabled';if(!t||t.status==='disabled')return;
var isLive=t.status==='live';
$('telemetryMeasurements').hidden=!isLive;$('telemetryLoading').hidden=isLive;
var loadingMap={
connecting:['Connecting to printer…','Establishing the read-only MQTT connection.',true],
waiting:['Loading humidity and temperature data…','Connected to the printer. Waiting for its next AMS report.',true],
stale:['Waiting for fresh humidity and temperature data…','Previous measurements have expired. Waiting for the next AMS report.',true],
disconnected:['Reconnecting to printer…','Humidity and temperature are unavailable. Retrying automatically.',true],
connection_rejected:['Printer rejected the MQTT connection','Check the printer access code and connection settings.',false],
subscription_rejected:['Printer rejected the MQTT subscription','Check the printer serial and telemetry settings.',false],
configuration_error:['Humidity and temperature unavailable','Check the MQTT configuration and container logs.',false]
};
var loading=loadingMap[t.status]||['Telemetry unavailable','Check the printer connection and container logs.',false];
function setChanged(id,value){if($(id).textContent!==value)text($(id),value);}
if(!isLive){setChanged('telemetryLoadingTitle',loading[0]);setChanged('telemetryLoadingDetail',t.diagnostic||loading[1]);$('telemetrySpinner').hidden=!loading[2];}
var rh=t.status==='live'&&typeof t.humidity_percent==='number'&&isFinite(t.humidity_percent)&&t.humidity_percent>=0&&t.humidity_percent<=100?t.humidity_percent:null;
var temp=t.status==='live'&&typeof t.temperature_c==='number'&&isFinite(t.temperature_c)?t.temperature_c:null;
var fahrenheit=unit==='F';
text($('rhValue'),rh===null?'—':rh+'% RH');text($('amsTemp'),temp===null?'—':(fahrenheit?temp*9/5+32:temp).toFixed(1)+(fahrenheit?' °F':' °C'));
var grade=t.status==='live'&&/^[A-E]$/.test(t.humidity_grade||'')?t.humidity_grade:null;
text($('rhGrade'),grade||'');
$('rhGrade').setAttribute('visibility',grade?'visible':'hidden');
$('amsTelemetry').setAttribute('aria-label','Read-only AMS telemetry'+(grade?' · Humidity grade '+grade:''));
var h=rh===null?0:38*rh/100;$('rhFill').setAttribute('y',40-h);$('rhFill').setAttribute('height',h);
var partial=isLive&&(rh===null||temp===null);
text($('telemetryStatus'),partial?'Awaiting remaining readings':'');
$('telemetryStatus').hidden=!partial;
function dateLabel(value){var d=new Date(value||'');return isNaN(d.getTime())?'—':d.toLocaleDateString()+' '+d.toLocaleTimeString();}
var times=t.field_read_at||{},parts=[],fields=[['humidity_percent','RH'],['temperature_c','Temp'],['humidity_grade','Grade']];
fields.forEach(function(f){if(times[f[0]])parts.push([f[1],times[f[0]]]);});
var split=parts.some(function(p){return p[1]!==t.last_read_at;});
var receipt=split?'Last reading · '+parts.map(function(p){return p[0]+': '+dateLabel(p[1]);}).join(' · '):'Last reading: '+dateLabel(t.last_read_at);
setChanged('telemetryReadAt',dateLabel(t.last_read_at));
setChanged('telemetryReadDetail',split?parts.map(function(p){return p[0]+': '+dateLabel(p[1]);}).join(' · '):'');
$('telemetryReadDetail').hidden=!split;
setChanged('telemetryLoadingReadAt',receipt);
$('telemetryLoadingReadAt').hidden=!t.last_read_at;
}
function updateSlotIndicators(){var p=state&&state.printer||{}, buttons=$('slots').getElementsByTagName('button');for(var i=0;i<buttons.length;i++){var btn=buttons[i],slot=btn.getAttribute?btn.getAttribute('data-slot'):btn.attributes['data-slot'];var label=btn.children[btn.children.length-1];if(!slot||!label)continue;var active=p.status==='live'&&p.active_slot===slot,reserved=p.status==='live'&&p.reserved_slots&&p.reserved_slots.indexOf(slot)!==-1;text(label,active?'Selected by AMS':reserved?'Reserved by job':'');label.hidden=!active&&!reserved;btn.className='slot'+(selected&&selected.slot===slot?' activeSlot':'')+(active?' printerActiveSlot':reserved?' printerReservedSlot':'');}}
function renderSlots(){var root=$('slots');root.textContent='';if(freshReadRequired){text($('slotSummary'),'Read required');text(root,'Assignment outcome uncertain. Tap Read AMS before editing again.');return;}var cached=!state.slots.length&&state.cached_slots,rows=cached?cached.slots:state.slots;text($('slotSummary'),cached?'Saved snapshot — not verified · '+new Date(cached.saved_at).toLocaleString():rows.length?rows.length+' verified slots':'Not yet read');if(!rows.length){text(root,'No verified slot snapshot. Tap Read AMS.');return;}if(cached){var hint=document.createElement('p');hint.className='slotSnapshotHint';text(hint,'Last known settings only. Confirm printer idle and tap Read AMS to unlock editing.');root.appendChild(hint);}rows.forEach(function(s){var b=document.createElement('button');b.className='slot'+(selected&&selected.slot===s.slot?' activeSlot':'');b.setAttribute('aria-pressed',selected&&selected.slot===s.slot?'true':'false');b.setAttribute('data-slot',s.slot);var title=document.createElement('strong');text(title,slotLabel(s.slot));b.appendChild(title);var sample=document.createElement('span');sample.className='sample';sample.style.backgroundColor=s.color.slice(0,7);b.appendChild(sample);var n=document.createElement('span');n.className='name';text(n,s.profile);b.appendChild(n);var h=document.createElement('small');text(h,s.color.slice(0,7));b.appendChild(h);var badge=document.createElement('small');badge.className='slotPrinterBadge';badge.hidden=true;b.appendChild(badge);b.disabled=!!cached;b.onclick=function(){if(busy()||noticeSlot)return;if(admission()==='blocked'){showSlotNotice(s.slot);return;}if(!cached)openEditor(s);};root.appendChild(b);});updateSlotIndicators();}
function loadCatalog(){if(catalogLoading||!state||state.data_diagnostic||needsSetup())return;var stamp=state.catalog.last_sync;catalogLoading=true;request('GET','/api/catalog',null,function(ok,r){catalogLoading=false;if(state&&state.catalog.last_sync===stamp&&ok&&Array.isArray(r)&&r.length){if(selected)closeEditor();catalog=r;catalogStamp=stamp;loadError='';}else if(state&&state.catalog.last_sync===stamp){catalogStamp=null;loadError='Catalog could not be loaded. Retrying…';}controls();});}
function schedulePoll(){pollTimer=setTimeout(poll,1000);}
function poll(){if(polling)return;if(pending){schedulePoll();return;}polling=true;var version=pollVersion;request('GET','/api/state',null,function(ok,r){polling=false;if(version!==pollVersion){schedulePoll();return;}if(ok&&r&&r.job&&r.catalog&&Array.isArray(r.slots)){if(!state||needsSetup())loadError='';state=r;renderTelemetry(r.telemetry,r.temperature_unit);renderPrinter(r.printer);if(freshReadRequested&&r.job.state==='done'&&(r.job.action==='read'||r.job.action==='refresh')){freshReadRequired=false;freshReadRequested=false;lastJob='';}var key=JSON.stringify([r.slots,r.cached_slots,r.job.state,r.job.action]);if(key!==lastJob){if(selected)closeEditor();renderSlots();lastJob=key;if(r.job.state==='done'&&r.job.action==='assign')catalogStamp=null;}updateSlotIndicators();if(needsSetup()){catalog=[];catalogStamp=null;text($('setupHint'),r.job.state==='error'?r.job.message:r.job.state==='running'?r.job.message:'Refresh the catalog to unlock AMS controls.');}else if(!ready()&&r.job.state!=='running'){loadCatalog();}if(r.job.state==='running')postNotice='';text($('status'),postNotice||r.job.message);var active=r.job.state==='running'&&r.job.total>0;$('progress').hidden=!active;$('progressLabel').hidden=!active;if(active){$('progressFill').style.width=((r.job.step-1)/r.job.total*100)+'%';text($('progressLabel'),'Stage '+r.job.step+' of '+r.job.total);}text($('catalogStatus'),r.catalog.last_sync?'Catalog: '+(r.catalog.due?'refresh due — confirm printer idle before refreshing':r.catalog.next_sync===null?'manual refresh only':'current')+' · Last sync '+new Date(r.catalog.last_sync).toLocaleString()+(r.catalog.next_sync?' · Next due '+new Date(r.catalog.next_sync).toLocaleString():''):'No catalog — refresh required');text($('refresh'),r.catalog.last_sync&&r.catalog.due?'Refresh catalog (due)':'Refresh catalog');}else{state=null;loadError=(r&&r.error)||'Connection lost. Retrying…';text($('status'),loadError);}controls();schedulePoll();});}
function showSlotNotice(slot){
 if(busy()||admission()!=='blocked')return;
 var p=state.printer||{},active=p.status==='live'&&p.active_slot===slot,
     reserved=p.status==='live'&&p.reserved_slots&&p.reserved_slots.indexOf(slot)!==-1;
 noticeSlot=slot;text($('slotNoticeTitle'),slotLabel(slot)+' — Editing unavailable');
 text($('slotNoticeMessage'),active||reserved?
 'You cannot change this filament slot because it is being used or is reserved for the current print. Wait until the print is complete.':
 'You cannot change this filament slot while the printer or AMS is busy. AMS-Touch cannot verify that editing this slot is safe for the current operation. Wait until the printer and AMS are idle.');
 $('slotNotice').hidden=false;
 $('workspace').setAttribute('aria-hidden','true');$('appHeader').setAttribute('aria-hidden','true');
 if($('slotNoticeClose').focus)$('slotNoticeClose').focus();
}
function closeSlotNotice(restore){
 var slot=noticeSlot;noticeSlot='';$('slotNotice').hidden=true;
 $('workspace').setAttribute('aria-hidden','false');$('appHeader').setAttribute('aria-hidden','false');
 if(restore){var buttons=$('slots').getElementsByTagName('button');for(var i=0;i<buttons.length;i++){
  var name=buttons[i].getAttribute?buttons[i].getAttribute('data-slot'):buttons[i].attributes['data-slot'];
  if(name===slot&&!buttons[i].disabled&&buttons[i].focus){buttons[i].focus();break;}
 }}
}
$('slotNoticeClose').onclick=function(){closeSlotNotice(true);};
$('slotNotice').onkeydown=function(e){if(e.key==='Escape'||e.keyCode===27){e.preventDefault();closeSlotNotice(true);}else if(e.key==='Tab'||e.keyCode===9){e.preventDefault();if($('slotNoticeClose').focus)$('slotNoticeClose').focus();}};
function openEditor(s){if(busy()||admission()==='blocked'||!ready()||(selected&&selected.slot===s.slot))return;if(!canDiscard())return;if(!catalog.length){text($('status'),'Catalog missing; refresh first.');return;}selected=s;draftIndex=-1;brandFilter='';materialFilter='';showAllProfiles=false;showFrequent=false;$('editor').hidden=false;$('workspace').className='editing';text($('slotTitle'),'Edit '+slotLabel(s.slot));text($('original'),'Current: '+s.profile+' / '+s.color.slice(0,7));$('remember').checked=false;$('filter').value='';var matches=[];catalog.forEach(function(p,i){if(p.profile===s.profile)matches.push(i);});if(matches.length===1)draftIndex=matches[0];$('hex').value=s.color.slice(0,7);text($('source'),'Current slot color. Tap Auto to suggest a color.');renderMaterial();preview();showPane('Material');renderSlots();if(window.innerWidth<540)$('editor').scrollIntoView();}
function matchingProfiles(brand,query){var terms=query.toLowerCase().trim().split(/\s+/);var matches=[];catalog.forEach(function(p,i){var hay=(p.manufacturer+' '+p.profile).toLowerCase();if((!brand||p.manufacturer===brand)&&terms.every(function(t){return hay.indexOf(t)!==-1;}))matches.push(i);});return matches;}
function chosen(){return draftIndex<0?null:catalog[draftIndex];}
function renderBrands(){var root=$('brandChoices'),brands=[];root.textContent='';
 var shortcut=document.createElement('button'),shortcutTitle=document.createElement('strong'),shortcutDetail=document.createElement('small'),n=frequentEntries().length;
 shortcut.type='button';shortcut.className='secondary brandChoice frequentBrand';text(shortcutTitle,'Frequently Used');text(shortcutDetail,n?n+' saved selection'+(n===1?'':'s'):'Learns as you use it');shortcut.appendChild(shortcutTitle);shortcut.appendChild(shortcutDetail);shortcut.setAttribute('aria-label','Frequently Used');shortcut.onclick=function(){if(busy())return;brandFilter='';materialFilter='';showAllProfiles=false;showFrequent=true;$('filter').value='';renderMaterial();};root.appendChild(shortcut);
 catalog.forEach(function(p){var found=null;for(var i=0;i<brands.length;i++){if(brands[i].name===p.manufacturer){found=brands[i];break;}}if(found)found.count++;else brands.push({name:p.manufacturer,count:1});});brands.forEach(function(brand){var b=document.createElement('button'),title=document.createElement('strong'),count=document.createElement('small');b.type='button';b.className='secondary brandChoice'+(chosen()&&chosen().manufacturer===brand.name?' currentBrand':'');text(title,brand.name);text(count,brand.count+' profile'+(brand.count===1?'':'s'));b.appendChild(title);b.appendChild(count);b.setAttribute('aria-label',brand.name+', '+brand.count+' profiles');b.onclick=function(){if(busy())return;brandFilter=brand.name;materialFilter='';showAllProfiles=false;showFrequent=false;$('filter').value='';renderMaterial();};root.appendChild(b);});}
// Group only catalog entries; known families are a naming heuristic, not a new profile.
function materialFamily(p){
 var name=p.profile.toUpperCase(),brand=p.manufacturer.toUpperCase();
 if(name.indexOf(brand+' ')===0)name=name.slice(brand.length+1);
 var hits=name.match(/(?:^|[^A-Z0-9])(?:PETG|PCTG|PET|PLA|ABS|ASA|TPU|TPE|PA(?:6|12|66)?|NYLON|PC|PVA|HIPS|PP|PPS|PEEK|PEI|EVA)(?=[^A-Z0-9]|$)/g)||[];
 var found=[];hits.forEach(function(x){x=x.replace(/^[^A-Z0-9]+/,'');if(x==='NYLON'||/^PA(?:6|12|66)?$/.test(x))x='PA / Nylon';if(found.indexOf(x)<0)found.push(x);});
 return found.length===1?found[0]:'Other';
}
function renderTypes(){
 var root=$('materialChoices'),types=[];root.textContent='';
 matchingProfiles(brandFilter,'').forEach(function(i){var family=materialFamily(catalog[i]),entry=null;types.forEach(function(t){if(t.name===family)entry=t;});if(entry)entry.count++;else types.push({name:family,count:1});});
 types.sort(function(a,b){if(a.name==='Other')return 1;if(b.name==='Other')return -1;return a.name.localeCompare(b.name);});
 types.forEach(function(t){var b=document.createElement('button'),title=document.createElement('strong'),count=document.createElement('small');b.type='button';b.className='secondary materialChoice';text(title,t.name);text(count,t.count+' profile'+(t.count===1?'':'s'));b.appendChild(title);b.appendChild(count);b.onclick=function(){if(busy())return;materialFilter=t.name;renderMaterial();};root.appendChild(b);});
}
function profileTile(i,entry,global){
 var p=catalog[i],b=document.createElement('button'),sw=document.createElement('span'),title=document.createElement('strong'),detail=document.createElement('small'),color=entry?entry.color:p.color;
 b.type='button';b.className='secondary profileChoice filamentTile'+(i===draftIndex?' chosenProfile':'');b.setAttribute('aria-pressed',i===draftIndex?'true':'false');
 sw.className='filamentTileSwatch'+(/^#[0-9a-f]{6}$/i.test(color||'')?'':' unknownSwatch');
 if(/^#[0-9a-f]{6}$/i.test(color||''))sw.style.backgroundColor=color;else text(sw,'?');
 text(title,global?p.manufacturer+' — '+p.profile:p.profile);
 text(detail,entry?entry.count+' verified change'+(entry.count===1?'':'s'):color?(p.source==='remembered'?'Saved color · ':'Suggested color · ')+color:'Choose color manually');
 b.appendChild(sw);b.appendChild(title);b.appendChild(detail);
 b.setAttribute('aria-label',title.textContent+(entry?' '+color+', '+detail.textContent:''));
 b.onclick=function(){if(busy()||admission()==='blocked')return;draftIndex=i;$('remember').checked=false;if(entry){$('hex').value=entry.color;text($('source'),'Previously verified selection');preview();}else autoColor();renderMaterial();showPane(/^#[0-9a-f]{6}$/i.test(color||'')?'Review':'Color');};
 return b;
}
function frequentEntries(){
 var entries=[];
 catalog.forEach(function(p,i){(p.usage||[]).forEach(function(row){if(/^#[0-9a-f]{6}$/i.test(row.color||'')&&typeof row.count==='number'&&row.count>0)entries.push({index:i,color:row.color,count:row.count,last_used:row.last_used||''});});});
 entries.sort(function(a,b){return b.count-a.count||b.last_used.localeCompare(a.last_used)||catalog[a.index].manufacturer.localeCompare(catalog[b.index].manufacturer)||catalog[a.index].profile.localeCompare(catalog[b.index].profile)||a.color.localeCompare(b.color);});
 return entries.slice(0,6);
}
function renderFrequent(){
 var entries=frequentEntries(),root=$('frequentChoices');root.textContent='';
 entries.forEach(function(e){root.appendChild(profileTile(e.index,e,true));});$('frequentEmpty').hidden=!!entries.length;
}
function renderMaterial(){
 var query=$('filter').value.trim(),showProfiles=!!(materialFilter||query||showAllProfiles),showMaterials=!!brandFilter&&!showProfiles,p=chosen();
 text($('draftProfile'),p?'Selected: '+p.profile:'No profile selected');
 $('brandPanel').hidden=showFrequent||showProfiles||showMaterials;$('materialPanel').hidden=showFrequent||!showMaterials;$('profilePanel').hidden=showFrequent||!showProfiles;$('frequentPanel').hidden=!showFrequent;
 if(showFrequent){renderFrequent();}
 else if(showProfiles){text($('profileHeading'),query?'Search results':showAllProfiles?'All profiles':brandFilter+' · '+materialFilter+' — choose filament');text($('backBrands'),query||showAllProfiles?'‹ Manufacturers':'‹ '+brandFilter+' materials');renderChoices();}
 else if(showMaterials){text($('materialHeading'),brandFilter+' — choose material');renderTypes();}
 else{renderBrands();$('profileChoices').textContent='';}
 controls();
}
function autoColor(){var p=chosen();$('hex').value=p&&p.color?p.color:selected.color.slice(0,7);text($('source'),p&&p.color?(p.source==='remembered'?'Remembered preference':'Suggested from profile name'):'No reliable color name; current color retained.');$('remember').checked=false;preview();}
function preview(){var c=$('hex').value;$('swatch').style.backgroundColor=/^#[0-9a-f]{6}$/i.test(c)?c:'transparent';updateReview();controls();}
function closeEditor(){selected=null;draftIndex=-1;brandFilter='';materialFilter='';showAllProfiles=false;showFrequent=false;$('editor').hidden=true;$('workspace').className='';if(state)renderSlots();controls();}
function canDiscard(){if(!selected)return true;var p=chosen();return !((p&&p.profile!==selected.profile)||$('hex').value.toUpperCase()!==selected.color.slice(0,7).toUpperCase()||$('remember').checked)||window.confirm('Discard unapplied changes to '+slotLabel(selected.slot)+'?');}
function renderChoices(){var root=$('profileChoices'),query=$('filter').value.trim(),global=!!query||showAllProfiles,indices=matchingProfiles(global?'':brandFilter,query);
 if(!global)indices=indices.filter(function(i){return materialFamily(catalog[i])===materialFilter;});
 root.textContent='';text($('matches'),indices.length+' matching profile'+(indices.length===1?'':'s'));
 if(!indices.length){text(root,'No matching profiles. Try another search.');return;}
 indices.forEach(function(i){root.appendChild(profileTile(i,null,global));});
}
function updateReview(){if(!selected)return;var p=chosen(),c=$('hex').value; text($('colorProfile'),p?p.profile:'Choose a filament first');text($('reviewCurrent'),selected.profile+' / '+selected.color.slice(0,7));text($('reviewProfile'),p?p.profile:'No filament selected');text($('reviewHex'),c);$('reviewSwatch').style.backgroundColor=/^#[0-9a-f]{6}$/i.test(c)?c:'transparent';text($('reviewRemember'),$('remember').checked?'Save this color preference.':'Do not change saved color preference.');}
function showPane(name){if(!selected||busy()||(name!=='Material'&&!chosen()))return;pane=name;['Material','Color','Review'].forEach(function(n){$('pane'+n).hidden=n!==name;$('tab'+n).className='secondary'+(n===name?' activeTab':'');$('tab'+n).setAttribute('aria-pressed',n===name?'true':'false');});updateReview();controls();}
function bindNavigation(){['Material','Color','Review'].forEach(function(n){$('tab'+n).onclick=function(){showPane(n);};});$('nextColor').onclick=function(){showPane('Color');};$('nextReview').onclick=function(){showPane('Review');};$('remember').onchange=function(){updateReview();controls();};var colors=[['White','#FFFFFF'],['Black','#000000'],['Grey','#808080'],['Red','#FF0000'],['Orange','#FFA500'],['Yellow','#FFFF00'],['Green','#008000'],['Blue','#0000FF'],['Purple','#800080'],['Pink','#FF69B4'],['Brown','#8B4513'],['Gold','#FFD700']];colors.forEach(function(c){var b=document.createElement('button'),sw=document.createElement('span');b.type='button';b.className='secondary paletteChoice';sw.style.backgroundColor=c[1];b.appendChild(sw);var label=document.createElement('span');text(label,c[0]);b.appendChild(label);b.onclick=function(){$('hex').value=c[1];text($('source'),'Manual color');preview();};$('palette').appendChild(b);});}
function start(data){if(noticeSlot||admission()==='blocked'||busy()||(data.action!=='refresh'&&!ready()))return;pending=true;pendingAction=data.action;postNotice='';pollVersion++;controls();request('POST','/api/operation',data,function(ok,r){pending=false;pendingAction='';if(ok){if(freshReadRequired&&(data.action==='read'||data.action==='refresh'))freshReadRequested=true;state.job={state:'running',action:data.action,message:'Operation accepted…',initial_setup:!state.catalog.last_sync&&data.action==='refresh'};text($('status'),'Operation accepted…');closeEditor();}else{postNotice=((r&&r.error)||'Operation request failed.')+(data.action==='assign'?' Read AMS before editing again; do not resend blindly.':' Check current state before retrying.');text($('status'),postNotice);if(data.action==='assign'){freshReadRequired=true;freshReadRequested=false;closeEditor();}state=null;lastJob='';loadError='Checking application state before another operation…';}controls();});}
$('loadingContinue').onclick=function(){if(state&&state.job.startup==='waiting'&&!pending){startupDashboardToken=state.csrf;controls();}};
$('loadingRetry').onclick=function(){if(pending||polling)return;if(pollTimer!==null)clearTimeout(pollTimer);poll();};
function startIdleOperation(action){if(busy()||admission()==='blocked'||(action!=='refresh'&&!ready()))return;if(admission()==='auto'){start({action:action,confirmed:true,idle_mode:'auto'});}else{manualAction=action;text($('manualTitle'),action==='refresh'?'Confirm catalog refresh':'Confirm AMS read');controls();}}
$('setupRefresh').onclick=function(){if(needsSetup())startIdleOperation('refresh');};
$('read').onclick=function(){startIdleOperation('read');};$('refresh').onclick=function(){startIdleOperation('refresh');};
$('manualCancel').onclick=function(){manualAction='';controls();};
$('manualProceed').onclick=function(){if(!manualAction||busy()||admission()==='blocked')return;var action=manualAction;manualAction='';start({action:action,confirmed:true,idle_mode:admission()==='auto'?'auto':'manual'});};
$('backFrequent').onclick=$('backManufacturer').onclick=function(){brandFilter='';materialFilter='';showAllProfiles=false;showFrequent=false;$('filter').value='';renderMaterial();};
$('backBrands').onclick=function(){if($('filter').value.trim()||showAllProfiles)brandFilter='';materialFilter='';showAllProfiles=false;showFrequent=false;$('filter').value='';renderMaterial();};
$('allProfiles').onclick=function(){if(busy())return;brandFilter='';materialFilter='';showAllProfiles=true;showFrequent=false;renderMaterial();};
$('filter').oninput=function(){brandFilter='';materialFilter='';showAllProfiles=false;showFrequent=false;renderMaterial();};
$('adjustReviewColor').onclick=function(){showPane('Color');};
$('resetUsage').onclick=function(){if(busy()||!window.confirm('Reset frequently used filament history? Catalog, slots and remembered colors are unchanged.'))return;pending=true;pendingAction='';pollVersion++;controls();request('POST','/api/usage/reset',{confirmed:true},function(ok,r){pending=false;if(ok){closeEditor();catalogStamp=null;loadCatalog();}else{text($('status'),(r&&r.error)||'Usage history could not be reset.');}controls();});};$('auto').onclick=autoColor;$('hex').oninput=function(){text($('source'),'Manual color');preview();};$('cancel').onclick=function(){if(canDiscard())closeEditor();};function applyReviewed(mode){var p=chosen();if(busy()||admission()!==mode||pane!=='Review'||!selected||!p||!/^#[0-9a-f]{6}$/i.test($('hex').value))return;start({action:'assign',confirmed:true,idle_mode:mode,slot:selected.slot,manufacturer:p.manufacturer,profile:p.profile,color:$('hex').value,remember:$('remember').checked,expected:{profile:selected.profile,color:selected.color}});}
$('apply').onclick=function(){applyReviewed('auto');};$('applyManual').onclick=function(){applyReviewed('manual');};bindNavigation();controls();poll();
}());
