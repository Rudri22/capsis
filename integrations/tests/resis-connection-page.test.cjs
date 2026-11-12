const {test}=require('node:test');
const assert=require('node:assert/strict');
const vm=require('node:vm');
const fs=require('node:fs');
const source=fs.readFileSync('web/static/js/resis-connection.js','utf8');

async function page(serverPaired=false,extensionPaired=false) {
 const elements={},messages=[],requests=[];
 let receive,reloads=0,sequence=0;
 for(const name of ['resis-auto-connect','resis-auto-sync','resis-connector-status'])
  elements[name]={hidden:false,disabled:false,textContent:'',addEventListener:(type,cb)=>elements[name][type]=cb,
   replaceChildren(...nodes){this.textContent=nodes.map(n=>n.textContent??'').join('');}};
 elements['resis-connect-panel']={dataset:{term:'202820',connected:String(serverPaired)},
  setAttribute:()=>{},querySelector:()=>({value:'csrf-token'})};
 const origin='http://127.0.0.1:8000';
 const window={addEventListener:(_,cb)=>receive=cb,postMessage:message=>{
  messages.push(message);
  queueMicrotask(()=>receive({source:window,origin,data:{channel:'capsis-resis-extension',
   id:message.id,ok:true,paired:extensionPaired}}));
 }};
 vm.runInNewContext(source,{
  document:{getElementById:id=>elements[id],
   createElement:()=>({className:'',textContent:'',setAttribute:()=>{}}),
   createTextNode:text=>({textContent:text})},window,location:{origin,href:origin+'/workflow/semesters/24/resis/',reload:()=>reloads++},
  crypto:{randomUUID:()=>String(++sequence)},URLSearchParams,setTimeout,clearTimeout,
  fetch:async(url,options)=>{requests.push({url,options});return {ok:true,
   headers:{get:()=> 'application/json'},json:async()=>({code:'A'.repeat(43)})};}
 });
 await new Promise(setImmediate);
 return {elements,messages,requests,reloads:()=>reloads};
}

test('page load only detects the extension; connection needs an explicit click',async()=>{
 const p=await page();
 assert.equal(p.requests.length,0);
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
 assert.equal(p.requests.length,0);
 assert.equal(p.reloads(),1);
});
