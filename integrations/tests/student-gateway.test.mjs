import {test} from 'node:test';
import assert from 'node:assert/strict';
import {createGateway} from '../google-student-form/student-gateway.mjs';
const origin='https://student.example';
const request=(value,headers={})=>new Request(origin+'/api/student',{method:'POST',headers:{'Content-Type':'application/json',...headers},body:JSON.stringify(value)});
test('student page uses same-origin service and never redirects the browser to Google',async()=>{
 const app=createGateway('<html>Student form</html>','https://script.google.com/macros/s/test/exec');
 const response=await app.fetch(new Request(origin));
 assert.equal(response.status,200);assert.match(await response.text(),/Student form/);
 assert.equal(response.headers.get('Location'),null);assert.equal(response.headers.get('Cache-Control'),'no-store');
});
test('only allowlisted student actions reach Google; visitor cookies are not forwarded',async()=>{
 const calls=[];const app=createGateway('form','https://script.google.com/macros/s/test/exec',async(url,options)=>{
  calls.push({url,options});return Response.json({ok:true,result:{accepting:true}});
 });
 const response=await app.fetch(request({method:'getPublicConfig',args:['202720']},{Cookie:'google-session=private'}));
 assert.equal(response.status,200);assert.equal(calls.length,1);
 assert.equal(calls[0].options.headers.Cookie,undefined);
 assert.equal(JSON.parse(calls[0].options.body).action,'student');
 for(const method of ['configure','responses','__proto__']){
  assert.equal((await app.fetch(request({method,args:['202720']}))).status,400);
 }
 assert.equal(calls.length,1);
});
test('cross-origin requests and oversized payloads are rejected before forwarding',async()=>{
 let forwarded=false;const app=createGateway('form','https://script.google.com/macros/s/test/exec',async()=>{forwarded=true;});
 assert.equal((await app.fetch(request({method:'getPublicConfig',args:['202720']},{Origin:'https://other.example'}))).status,403);
 assert.equal((await app.fetch(request({method:'submitStudentRequest',args:['202720',{reason:'x'.repeat(65000)},'receipt','token','version']}))).status,413);
 assert.equal(forwarded,false);
});
test('Google outages retain answers and return a useful error without response internals',async()=>{
 const app=createGateway('form','https://script.google.com/macros/s/test/exec',async()=>{throw new Error('private-provider-details');});
 const response=await app.fetch(request({method:'getPublicConfig',args:['202720']}));
 assert.equal(response.status,503);const text=await response.text();assert.match(text,/answers are still/);assert.doesNotMatch(text,/private-provider/);
});
