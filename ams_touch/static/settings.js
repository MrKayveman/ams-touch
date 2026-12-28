'use strict';
const el=id=>document.getElementById(id);
let csrf='', initial=null, busy=false;
const status=message=>{el('settingsStatus').textContent=message;};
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
el('settingsForm').addEventListener('submit',async e=>{
 e.preventDefault();if(busy||!initial)return;
 const payload={studio_url:el('studioUrl').value,studio_user:el('studioUser').value,studio_password:el('studioPassword').value,studio_verify:el('studioVerify').checked,temperature_unit:el('temperatureUnit').value,auto_read:el('autoRead').checked,mqtt_enabled:el('mqttEnabled').checked,printer_host:el('printerHost').value,printer_serial:el('printerSerial').value,printer_code:el('printerCode').value,verified_leaf:el('verifiedLeaf').checked};
 busy=true;el('saveSettings').disabled=true;status(payload.mqtt_enabled?'Verifying Studio and the printer certificate, then saving settings…':'Verifying Studio and saving settings…');
 try{
   const response=await fetch('/api/settings',{method:'POST',headers:{'Content-Type':'application/json','X-AMS-CSRF':csrf},body:JSON.stringify(payload)});
   const result=await response.json();
   if(!response.ok||!result.saved){status(result.error||'Unable to save settings.');return;}
   el('studioPassword').value='';el('printerCode').value='';
   status('Settings saved. AMS-Touch is reloading its connection. Return to the dashboard shortly.');
   el('settingsForm').hidden=true;
 }catch(e){status('Connection interrupted. Do not submit again blindly; reload settings or return to the dashboard to check whether the save completed.');}
 finally{busy=false;el('saveSettings').disabled=false;}
});
init();
