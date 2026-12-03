const {test} = require('node:test');
const assert = require('node:assert/strict');
const vm = require('node:vm');
const fs = require('node:fs');
const source = fs.readFileSync('integrations/resis-connector/background.js','utf8');
const id='abcdefghijklmnopabcdefghijklmnop';
const origin='chrome-extension://'+id+'/';
const code='A'.repeat(43);
const app={id,url:'http://127.0.0.1:8000/workflow/semesters/24/resis/',frameId:0};

function worker(initial={},readResult=null,failures={}) {
 let listener; const state={...initial}; const calls=[]; const events={};
 const chrome={
  storage:{local:{get:async()=>{if(failures.storage)throw new Error('Storage unavailable');return state;},set:async value=>Object.assign(state,value)}},
  alarms:{create:()=>{if(failures.alarm)throw new Error('Alarm unavailable');return Promise.resolve();},onAlarm:{addListener:cb=>events.alarm=cb}},
  runtime:{id,getURL:path=>origin+path,onStartup:{addListener:cb=>events.startup=cb},
   onMessage:{addListener:callback=>listener=callback}},
  tabs:{query:async()=>[{id:1}],sendMessage:async()=>readResult || ({ok:true,payload:{courses:{}}}),
   onUpdated:{addListener:cb=>events.updated=cb},onRemoved:{addListener:cb=>events.removed=cb}}
 };
 vm.runInNewContext(source,{chrome,URL,AbortSignal,fetch:async(url,options)=>{
  calls.push({url,options});
  return {ok:true,json:async()=>url.endsWith('/pair/')
   ? {token:'private-persistent-token',term:'202820',name:'Spring 2027-2028'}
   : {sections:10,message:'Updated',updated:'test'}};
 }});
 return {state,calls,listener,events,send:(message,sender=app)=>new Promise(resolve=>{
  const accepted=listener(message,sender,resolve);
  if(accepted!==true) resolve(undefined);
 })};
}

test('local page pairs one semester without receiving the persistent token',async()=>{
 const w=worker();
 const result=await w.send({action:'app-pair',code,term:'202820'});
 assert.equal(result.ok,true);
 assert.equal(w.state.connection.term,'202820');
 assert.equal(w.state.connection.token,'private-persistent-token');
 assert.equal(result.token,undefined);
 const status=await w.send({action:'app-status',term:'202820'});
 assert.equal(status.paired,true);
 assert.equal(status.token,undefined);
 assert.ok(!JSON.stringify(result).includes('private-persistent-token'));
});

test('RESIS, foreign hosts, wrong ports and iframes cannot initiate pairing',async()=>{
 for(const sender of [
  {...app,url:'https://resis.org/'},
  {...app,url:'http://127.0.0.1.evil.example:8000/workflow/semesters/24/resis/'},
  {...app,url:'http://127.0.0.1:9000/workflow/semesters/24/resis/'},
  {...app,url:'http://127.0.0.1:8000/another-page/'},
  {...app,frameId:1}, {...app,id:'foreign'},
  {id,url:origin+'popup.html'}
 ]) {
  const w=worker();
  assert.equal(await w.send({action:'app-pair',code,term:'202820'},sender),undefined);
  assert.equal(w.calls.filter(c=>!c.url.endsWith('/heartbeat/')).length,0);
 }
});

test('page cannot use popup-only commands or sync a different paired semester',async()=>{
 const w=worker({connection:{term:'202720',token:'private'}});
 assert.equal(await w.send({action:'pair',code}),undefined);
 assert.equal((await w.send({action:'app-sync',term:'202820'})).ok,false);
 assert.equal(w.calls.filter(c=>!c.url.endsWith('/heartbeat/')).length,0);
});

test('the existing popup still pairs, while other extension pages cannot',async()=>{
 const w=worker();
 assert.equal((await w.send({action:'pair',code},{id,url:origin+'popup.html'})).ok,true);
 assert.equal(await w.send({action:'pair',code},{id,url:origin+'background.js'}),undefined);
});

test('invalid code is rejected before any request leaves the worker',async()=>{
 const w=worker();
 assert.equal((await w.send({action:'app-pair',code:'bad',term:'202820'})).ok,false);
 assert.equal(w.calls.filter(c=>!c.url.endsWith('/heartbeat/')).length,0);
});
test('sync preserves the real semester error instead of incorrectly asking for sign in',async()=>{
 const w=worker({connection:{term:'202820',name:'Spring 2027-2028',token:'private'}},
  {ok:false,code:'TERM_UNAVAILABLE',error:'Spring 2027-2028 is not available in RESIS yet.'});
 const result=await w.send({action:'app-sync',term:'202820'});
 assert.equal(result.ok,false);
 assert.match(result.message,/not available in RESIS/);
 assert.equal(w.calls.filter(c=>!c.url.endsWith('/heartbeat/')).length,0);
});

test('local content relay accepts only same-window, same-origin allowed messages',async()=>{
 const relay=fs.readFileSync('integrations/resis-connector/capsis.js','utf8');
 let listener; const calls=[],posts=[];
 const window={addEventListener:(_,cb)=>listener=cb,postMessage:(msg,target)=>posts.push({msg,target})};
 vm.runInNewContext(relay,{location:{origin:'http://127.0.0.1:8000',pathname:'/workflow/semesters/24/resis/'},
  window,chrome:{runtime:{sendMessage:async msg=>{calls.push(msg);return {ok:true,message:'Connected'};}}}});
 const data={channel:'capsis-resis-page',action:'pair',id:'request-1',code,term:'202820'};
 await listener({source:{},origin:'http://127.0.0.1:8000',data});
 await listener({source:window,origin:'https://resis.org',data});
 await listener({source:window,origin:'http://127.0.0.1:8000',data:{...data,action:'unknown'}});
 assert.equal(calls.length,0);
 await listener({source:window,origin:'http://127.0.0.1:8000',data});
 assert.equal(calls.length,1);
 assert.equal(calls[0].action,'app-pair');
 assert.equal(posts.at(-1).msg.id,'request-1');
 assert.equal(posts.at(-1).target,'http://127.0.0.1:8000');
});

test('malformed messages and incomplete tab events do not throw',async()=>{
 const w=worker();
 for(const message of [null,undefined,0,'sync',{},[]]) {
  assert.equal(w.listener(message,app,()=>assert.fail('Malformed message was accepted')),undefined);
 }
 assert.equal(w.listener({action:'app-status'},undefined,()=>assert.fail()),undefined);
 assert.doesNotThrow(()=>w.events.updated(1,undefined,undefined));
 assert.doesNotThrow(()=>w.events.updated(1,{status:'complete'},undefined));
});

test('startup storage failures are handled and preserve the pairing',async()=>{
 const connection={term:'202720',token:'private'};
 const w=worker({connection},null,{storage:true});
 assert.equal(w.events.startup(),undefined);
 await new Promise(resolve=>setImmediate(resolve));
 assert.equal(w.state.connection,connection);
 assert.match(w.state.status.message,/pairing has been kept/);
 assert.equal(w.calls.length,0);
});

test('a synchronous alarm failure does not escape the startup event handler',async()=>{
 const w=worker({},null,{alarm:true});
 assert.doesNotThrow(()=>w.events.startup());
 await new Promise(resolve=>setImmediate(resolve));
 assert.match(w.state.status.message,/automatic check could not finish/);
});

test('closing a requesting page does not cause a second failing reply or lose pairing',async()=>{
 const connection={term:'202720',token:'private'};
 const w=worker({connection});
 let replies=0;
 assert.equal(w.listener({action:'app-status',term:'202720'},app,()=>{
  replies++;throw new Error('Message port closed');
 }),true);
 await new Promise(resolve=>setImmediate(resolve));
 assert.equal(replies,1);
 assert.equal(w.state.connection,connection);
});
