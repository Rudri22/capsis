const {test}=require('node:test');
const assert=require('node:assert/strict');
const vm=require('node:vm');
const fs=require('node:fs');
const source=fs.readFileSync('web/static/js/resis-connection.js','utf8');

async function page(serverPaired=false,extensionPaired=false,respond=true,remoteOnline=false,origin='http://127.0.0.1:8000',timeout=false) {
 const elements={},messages=[],requests=[],timers=[];
 let receive,reloads=0,sequence=0;
 for(const name of ['resis-auto-connect','resis-auto-sync','resis-connector-status','resis-browser-help','resis-copy-link','resis-check-again','resis-chrome-url'])
  elements[name]={hidden:false,disabled:false,textContent:'',addEventListener:(type,cb)=>elements[name][type]=cb,
   replaceChildren(...nodes){this.textContent=nodes.map(n=>n.textContent??'').join('');}};
 elements['resis-connect-panel']={dataset:{term:'202820',connected:String(serverPaired)},
  setAttribute:()=>{},querySelector:()=>({value:'csrf-token'})};
 const window={addEventListener:(_,cb)=>receive=cb,postMessage:message=>{
  messages.push(message);
  if (!respond) return;
  queueMicrotask(()=>receive({source:window,origin,data:{channel:'capsis-resis-extension',
   id:message.id,ok:true,paired:extensionPaired}}));
 }};
 vm.runInNewContext(source,{
  document:{getElementById:id=>elements[id],
   createElement:()=>({className:'',textContent:'',setAttribute:()=>{}}),
   createTextNode:text=>({textContent:text})},window,location:{origin,pathname:'/workflow/semesters/24/resis/',href:origin+'/workflow/semesters/24/resis/',reload:()=>reloads++},
  crypto:{randomUUID:()=>String(++sequence)},URLSearchParams,setTimeout:(fn,delay)=>{const timer={fn,delay};timers.push(timer);return timer;},clearTimeout:t=>{t.cleared=true;},
  AbortSignal,
  fetch:async(url,options)=>{requests.push({url,options});
   if (timeout) throw Object.assign(new Error('timed out'),{name:'TimeoutError'});
   return {ok:true,
   headers:{get:()=> 'application/json'},json:async()=>url.includes('?status=1') ? ({paired:serverPaired,online:remoteOnline,resis_open:remoteOnline,received:''}) : ({code:'A'.repeat(43)})};}
 });
 await new Promise(setImmediate);
 return {elements,messages,requests,timers,reloads:()=>reloads,enable:()=>{respond=true;},ready:()=>receive({source:window,origin,data:{channel:'capsis-resis-extension',ready:true}}),fail:message=>receive({source:window,origin,data:{channel:'capsis-resis-extension',id:messages.at(-1).id,ok:false,message}})};
}

test('page load only detects the extension; connection needs an explicit click',async()=>{
 const p=await page();
 assert.equal(p.requests.filter(r=>r.options.method==='POST').length,0);
 assert.equal(p.messages.length,1);
 assert.equal(p.messages[0].action,'status');
 await p.elements['resis-auto-connect'].click();
 assert.equal(p.requests.length,1);
 assert.equal(p.requests[0].options.headers['X-CSRFToken'],'csrf-token');
 assert.equal(p.requests[0].options.body.get('action'),'auto_pair');
 assert.equal(p.messages.at(-1).action,'pair');
 assert.equal(p.messages.at(-1).term,'202820');
 assert.equal(p.reloads(),1);
});

test('a revoked server connection does not look paired merely because Chrome retained its token',async()=>{
 const p=await page(false,true);
 assert.equal(p.elements['resis-auto-connect'].hidden,false);
 assert.equal(p.elements['resis-auto-sync'].hidden,true);
});

test('paired page syncs without rotating the pairing code',async()=>{
 const p=await page(true,true);
 assert.equal(p.elements['resis-auto-connect'].hidden,true);
 assert.equal(p.elements['resis-auto-sync'].hidden,false);
 await p.elements['resis-auto-sync'].click();
 assert.equal(p.messages.at(-1).action,'sync');
 assert.equal(p.requests.filter(r=>r.options.method==='POST').length,0);
 assert.equal(p.reloads(),1);
});


test('an unavailable extension gives browser guidance instead of a dead connect button',async()=>{
 const p=await page(false,false,false);
 p.timers[0].fn();await new Promise(setImmediate);
 assert.equal(p.elements['resis-browser-help'].hidden,false);
 assert.equal(p.elements['resis-auto-connect'].hidden,true);
 assert.equal(p.elements['resis-auto-sync'].hidden,true);
 assert.match(p.elements['resis-connector-status'].textContent,/cannot communicate with this page/);
 assert.equal(p.requests.filter(r=>r.options.method==='POST').length,0);
 p.enable();await p.elements['resis-check-again'].click();
 assert.equal(p.elements['resis-browser-help'].hidden,true);
 assert.equal(p.elements['resis-auto-connect'].hidden,false);
 assert.equal(p.requests.filter(r=>r.options.method==='POST').length,0);
});

test('a late initial timeout cannot hide a connector discovered by its ready event',async()=>{
 const p=await page(false,false,false);
 p.enable();p.ready();await new Promise(setImmediate);
 p.timers[0].fn();await new Promise(setImmediate);
 assert.equal(p.elements['resis-browser-help'].hidden,true);
 assert.equal(p.elements['resis-auto-connect'].hidden,false);
});

 test('a responding content bridge reports worker errors without claiming the extension is missing',async()=>{
 const p=await page(false,false,false);
 p.fail('Extension context invalidated. Reload the connector.');await new Promise(setImmediate);
 assert.match(p.elements['resis-connector-status'].textContent,/present but could not respond/);
 assert.match(p.elements['resis-connector-status'].textContent,/context invalidated/);
 assert.equal(p.elements['resis-browser-help'].hidden,false);
 assert.equal(p.requests.filter(r=>r.options.method==='POST').length,0);
 });


test('paired Chrome presence enables sync from a browser without extension support',async()=>{
 const p=await page(true,true,false,true);
 assert.equal(p.messages.length,0);
 assert.equal(p.elements['resis-auto-sync'].hidden,false);
 assert.equal(p.elements['resis-auto-sync'].disabled,false);
 assert.match(p.elements['resis-connector-status'].textContent,/RESIS detected in Chrome/);
 assert.equal(p.elements['resis-browser-help'].hidden,true);
 assert.equal(p.requests.filter(r=>r.options.method==='POST').length,0);
});

test('a different local port gives the working Chrome URL without a stuck check',async()=>{
 const p=await page(false,false,false,false,'http://127.0.0.1:8001');
 assert.equal(p.messages.length,0);
 assert.equal(p.elements['resis-browser-help'].hidden,false);
 assert.equal(p.elements['resis-check-again'].disabled,false);
 assert.match(p.elements['resis-connector-status'].textContent,/127.0.0.1:8000/);
 assert.equal(p.elements['resis-chrome-url'].value,'http://127.0.0.1:8000/workflow/semesters/24/resis/');
});

test('a timed-out server check still tries the direct connector',async()=>{
 const p=await page(true,true,true,false,undefined,true);
 assert.equal(p.requests[0].options.signal.aborted,false);
 assert.equal(p.messages[0].action,'status');
 assert.equal(p.elements['resis-auto-sync'].disabled,false);
 assert.equal(p.elements['resis-check-again'].disabled,false);
});
