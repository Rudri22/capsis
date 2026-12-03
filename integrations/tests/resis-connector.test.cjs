const {test} = require('node:test');
const assert = require('node:assert/strict');
const vm = require('node:vm');
const fs = require('node:fs');
const source = fs.readFileSync('integrations/resis-connector/resis.js','utf8');
let listener, observed;
const row={crn:'21259',subject:'EECE',num:'210',section:'1',title:'Circuits',mainProf:'Teacher',seats:{capacity:'18',reserved:'4'},sessions:[],private:'do not copy'};
vm.runInNewContext(source,{
 chrome:{runtime:{id:'test',onMessage:{addListener:f=>listener=f}}},
 document:{getElementById:()=>({options:[{value:'202720'}]})},
 URLSearchParams,AbortSignal,
 fetch:async(url,options)=>{observed={url,options};return {ok:true,json:async()=>({semester:{time:'Nov 07 2026, 17:15:26',semester:'Spring 2026-2027',courses:{21259:row,12345:{...row,crn:'12345',subject:'MATH',num:'201'}}},registered:{private:'saved schedule'}})}}
});
test('only course allowlist leaves signed-in page',async()=>{
 const result=await new Promise(resolve=>listener({action:'readCourses',term:'202720'},{id:'test'},resolve));
 assert.equal(result.ok,true);
 assert.deepEqual(Object.keys(result.payload).sort(),['courses','semester','time']);
 assert.deepEqual(Object.keys(result.payload.courses),['12345','21259']);
 assert.equal(result.payload.courses['12345'].subject,'MATH');
 assert.equal(result.payload.courses['12345'].private,undefined);
 assert.equal(result.payload.courses['21259'].private,undefined);
 assert.equal(result.payload.registered,undefined);
 assert.equal(observed.options.credentials,'same-origin');
 assert.equal(observed.url,'/server/process.php?process=download');
 assert.equal(observed.options.body.get('semesterID'),'202720');
});
test('foreign sender cannot trigger source read',()=>{
 assert.equal(listener({action:'readCourses',term:'202720'},{id:'foreign'},()=>assert.fail()),undefined);
});
test('unavailable semester reports the mismatch without fetching another semesters courses',async()=>{
 observed=null;
 const result=await new Promise(resolve=>listener({action:'readCourses',term:'202820',termName:'Spring 2027-2028'},{id:'test'},resolve));
 assert.equal(result.ok,false);
 assert.equal(result.code,'TERM_UNAVAILABLE');
 assert.match(result.error,/Spring 2027-2028 is not available/);
 assert.equal(observed,null);
});

test('malformed messages are ignored and closed callers do not trigger an unhandled reply',async()=>{
 assert.equal(listener(null,{id:'test'},()=>assert.fail()),undefined);
 assert.equal(listener({action:'readCourses'},undefined,()=>assert.fail()),undefined);
 let replies=0;
 listener({action:'readCourses',term:'202720'},{id:'test'},()=>{
  replies++;throw new Error('Message port closed');
 });
 await new Promise(resolve=>setImmediate(resolve));
 assert.equal(replies,1);
});
