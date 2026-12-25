const fs=require('fs'),vm=require('vm'),assert=require('assert');
const src=fs.readFileSync('ams_touch/static/app.js','utf8');
const html=fs.readFileSync('ams_touch/static/index.html','utf8');
const elements={};
for(const m of html.matchAll(/<([a-z]+)[^>]*\bid="([^"]+)"[^>]*>/g))elements[m[2]]={hidden:/\bhidden\b/.test(m[0]),textContent:''};
const context={state:null,pending:false,pendingAction:'',loadError:'',startupDashboardToken:null,needsSetup:()=>false,ready:()=>true,$:id=>elements[id],text:(el,t)=>{el.textContent=t;}};
vm.createContext(context);
vm.runInContext(src.slice(src.indexOf('function loadingScreen()'),src.indexOf('function admission()')),context);
context.controls=context.loadingScreen;
vm.runInContext(src.split('\n').find(l=>l.startsWith("$('loadingContinue').onclick=")),context);
function update(job,csrf='first'){context.state={job,csrf};context.loadingScreen();}
function blocked(expected){assert.equal(elements.loadingScreen.hidden,!expected);assert.equal(elements.workspace.hidden,expected);assert.equal(elements.appHeader.hidden,expected);}
const waiting={state:'idle',startup:'waiting',message:'Waiting for verified idle.'};
update(waiting);blocked(true);assert.match(elements.loadingTitle.textContent,/starting up/i);assert.equal(elements.loadingMessage.textContent,waiting.message);assert.equal(elements.loadingStartupIntro.hidden,false);assert.equal(elements.loadingContinue.hidden,false);
elements.loadingContinue.onclick();blocked(false);
update(waiting);blocked(false);
update(waiting,'new-container');blocked(true);
update({state:'running',startup:'reading',action:'read',message:'Reading Slot 2...',step:2,total:4},'new-container');blocked(true);assert.equal(elements.loadingContinue.hidden,true);assert.equal(elements.loadingStage.hidden,false);assert.equal(elements.loadingStage.textContent,'Stage 2 of 4');
update({state:'done',action:'read',message:'All four slots read.'},'new-container');blocked(false);
update(waiting,'timeout');blocked(true);update({state:'idle',message:'Startup skipped'},'timeout');blocked(false);
update(waiting,'failure');blocked(true);update({state:'error',action:'read',message:'Read failed'},'failure');blocked(false);
update({state:'running',action:'read',message:'Reading Slot 1',step:1,total:4});blocked(true);assert.equal(elements.loadingStartupIntro.hidden,true);assert.match(elements.loadingTitle.textContent,/Reading AMS/);
context.state=null;context.loadError='Offline';context.loadingScreen();blocked(true);assert.equal(elements.loadingRetry.hidden,false);assert.equal(elements.loadingContinue.hidden,true);
console.log('Startup waiting, continue, new container, read stages, timeout and error recovery passed');
