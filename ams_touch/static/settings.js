'use strict';
const el=id=>document.getElementById(id);
let csrf='', initial=null, busy=false, saved=false,reloadFrom='';
const status=message=>{el('settingsStatus').textContent=message;};
function showLoading(title,message){
 el('settingsHeader').hidden=true;el('settingsMain').hidden=true;
 el('loadingTitle').textContent=title;el('loadingMessage').textContent=message;
 el('loadingSpinner').hidden=false;el('loadingRetry').hidden=true;el('loadingLinks').hidden=true;
 el('loadingScreen').hidden=false;el('loadingTitle').focus();
}
function showFormError(message){
 el('loadingScreen').hidden=true;el('settingsHeader').hidden=false;el('settingsMain').hidden=false;
 status(message);el('settingsStatus').focus();
}
function showReloadProblem(message,canRetry){
 el('loadingTitle').textContent='Connection interrupted';
 el('loadingMessage').textContent=message;
 el('loadingSpinner').hidden=true;el('loadingRetry').hidden=!canRetry;el('loadingLinks').hidden=false;
 (canRetry?el('loadingRetry'):el('loadingTitle')).focus();
}
const delay=ms=>new Promise(resolve=>setTimeout(resolve,ms));
async function checkReload(){
 // A save updates the old settings object before the server actually restarts.
 // Wait for a different instance's CSRF token, not just a successful HTTP GET.
 const controller=typeof AbortController==='function'?new AbortController():null;
 let timer;
 try{
   const state=await Promise.race([
     fetch('/api/state',{cache:'no-store',...(controller?{signal:controller.signal}:{})}).then(r=>r.ok?r.json():null),
     new Promise(resolve=>{timer=setTimeout(()=>{if(controller)controller.abort();resolve(null);},3000);})
   ]);
   return !!(state&&typeof state.csrf==='string'&&state.csrf&&state.csrf!==reloadFrom&&state.settings_required===false);
 }catch(e){return false;}
 finally{clearTimeout(timer);}
}
async function waitForReload(){
 showLoading('Settings saved','Reconnecting to AMS-Touch. The dashboard will open automatically.');
 const deadline=Date.now()+30000;
 while(Date.now()<deadline){
   if(await checkReload()){window.location.replace('/');return;}
   await delay(1000);
 }
 showReloadProblem('Settings were saved, but AMS-Touch has not finished reconnecting. Retry the connection or open the dashboard. Do not submit the settings again.',true);
}
function sync(){
  el('mqttFields').hidden=!el('mqttEnabled').checked;
  el('autoRead').disabled=!el('mqttEnabled').checked;
  const host=el('printerHost').value.trim(), serial=el('printerSerial').value.trim();
  const studio=el('studioContainer').value, dir=el('hostAppdata').value;
  if(/^\d{1,3}(\.\d{1,3}){3}$/.test(host)&&/^[a-zA-Z0-9]{8,40}$/.test(serial)&&/^[a-zA-Z0-9][a-zA-Z0-9_.-]*$/.test(studio)&&/^\/[a-zA-Z0-9/_.-]+$/.test(dir)){
    el('helperCommand').textContent='curl -fsSL https://raw.githubusercontent.com/MrKayveman/ams-touch/fdb19e5356d41964326737e7d0d5176bbaa11930/scripts/prepare-mqtt-certificate.sh -o /tmp/prepare-mqtt-certificate.sh\nbash /tmp/prepare-mqtt-certificate.sh '+studio+' '+host+' '+serial+' '+dir;
  }else el('helperCommand').textContent='Enter the printer IP, serial, Studio container name and absolute appdata path to generate the command.';
}
async function getSettings(){
 const r=await fetch('/api/settings',{cache:'no-store'});
 if(!r.ok)throw Error('Unable to read settings. Reload the page.');
 return r.json();
}
function showCert(s){
 el('certificateStatus').textContent=s.leaf_ready?'A printer-leaf.pem file is readable. Confirm it was independently verified for THIS printer.':'No readable printer-leaf.pem found in appdata. Run the helper before enabling telemetry.';
 el('verifiedLeaf').disabled=!s.leaf_ready;
 if(!s.leaf_ready)el('verifiedLeaf').checked=false;
}
async function init(){
 try{
   const s=await getSettings();initial=s;csrf=s.csrf;
   el('studioUrl').value=s.studio_url;el('studioUser').value=s.studio_user;
   el('studioPassword').placeholder=s.studio_password_set?'Leave blank to keep password for same address/user':'Enter container password';
   el('studioPassword').required=!s.studio_password_set;
   el('studioVerify').checked=s.studio_verify;
   el('temperatureUnit').value=s.temperature_unit;el('autoRead').checked=s.auto_read;
   el('mqttEnabled').checked=s.mqtt_enabled;el('printerHost').value=s.printer_host;el('printerSerial').value=s.printer_serial;
   el('printerCode').placeholder=s.printer_code_set?'Leave blank to keep code for same printer':'Enter LAN access code';
   showCert(s);sync();el('settingsForm').hidden=false;
   status(s.data_diagnostic||(s.invalid_settings?'Stored settings could not be loaded safely. Enter new settings.':s.configured?'Review and update your settings.':'Complete the Bambu Studio connection. MQTT is optional.'));
   el('saveSettings').disabled=!!s.data_diagnostic;
 }catch(e){status('Could not load settings. Refresh the page.');}
}
el('mqttEnabled').addEventListener('change',sync);
for(const id of ['printerHost','printerSerial','studioContainer','hostAppdata'])el(id).addEventListener('input',()=>{if(id==='printerHost'||id==='printerSerial')el('verifiedLeaf').checked=false;sync();});
el('checkCertificate').addEventListener('click',async()=>{try{const s=await getSettings();showCert(s);csrf=s.csrf;}catch(e){status('Unable to check the certificate file.');}});
el('loadingRetry').addEventListener('click',async()=>{
 if(busy||!saved)return;
 busy=true;
 try{await waitForReload();}finally{busy=false;}
});
el('settingsForm').addEventListener('submit',async e=>{
 e.preventDefault();if(busy||saved||!initial||!el('loadingScreen').hidden)return;
 const payload={studio_url:el('studioUrl').value,studio_user:el('studioUser').value,studio_password:el('studioPassword').value,studio_verify:el('studioVerify').checked,temperature_unit:el('temperatureUnit').value,auto_read:el('autoRead').checked,mqtt_enabled:el('mqttEnabled').checked,printer_host:el('printerHost').value,printer_serial:el('printerSerial').value,printer_code:el('printerCode').value,verified_leaf:el('verifiedLeaf').checked};
 busy=true;reloadFrom=csrf;el('saveSettings').disabled=true;showLoading('Applying settings…',payload.mqtt_enabled?'Verifying Studio and the printer certificate, then saving settings…':'Verifying Studio and saving settings…');
 try{
   const response=await fetch('/api/settings',{method:'POST',headers:{'Content-Type':'application/json','X-AMS-CSRF':reloadFrom},body:JSON.stringify(payload)});
   const result=await response.json();
   if(!response.ok||!result.saved){
     if(response.status>=400&&response.status<500){
       showFormError(result.error||'Unable to save settings.');return;
     }
     throw Error('Save outcome unknown');
   }
   saved=true;
   el('studioPassword').value='';el('printerCode').value='';
   await waitForReload();
 }catch(e){
   // A lost POST response might follow a completed save. Never replay it.
   showReloadProblem(saved?'Settings were saved. Retry the connection or open the dashboard.':'Unable to confirm the save. Reload settings or open the dashboard to check whether it completed. Do not submit again blindly.',saved);
 }
 finally{busy=false;el('saveSettings').disabled=saved||!el('loadingScreen').hidden;}
});
init();
