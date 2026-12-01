const {test}=require('node:test');
const assert=require('node:assert/strict');
const fs=require('node:fs');
const vm=require('node:vm');
const crypto=require('node:crypto');
const path=require('node:path');
const sandbox=vm.createContext({});
vm.runInContext(fs.readFileSync(path.join(__dirname,'../google-student-form/Rules.gs'),'utf8'),sandbox);
const section={id:'resis:21457',course:null,code:'ENGL 203',number:'1',crn:'21457',meetings:[{days:'MWF',start:600,end:650}]};
const config={fields:[
 {name:'student_id',label:'Student ID',required:true},
 {name:'course',label:'Course',required:true,choices:[['1','EECE 310']]},
 {name:'requested_section',label:'Section',choices:[['2','Section 2']]},
 {name:'current_section',label:'Current section',choices:[['3','Section 3']]},
 {name:'request_purpose',label:'Purpose',choices:[['capacity','Capacity'],['section_change','Change']]},
 {name:'current_schedule',label:'Schedule',multiple:true},
 {name:'schedule_status',label:'Registration',choices:[['listed','Listed'],['empty','Empty']]}
],sections:[section,{id:2,course:1},{id:3,course:1}]};
const answer={student_id:'012345678',course:'1',request_purpose:'capacity',current_schedule:['resis:21457'],schedule_status:'listed'};
test('CRN selection resolves exact section, days and minutes, including another department',()=>{
 const result=sandbox.validateStudentAnswers_(config,answer);
 assert.equal(result.answers.student_id,'012345678');
 assert.equal(result.schedule[0].code,'ENGL 203');
 assert.deepEqual(result.schedule[0].meetings,section.meetings);
});
test('forged section and unknown fields fail',()=>{
 assert.throws(()=>sandbox.validateStudentAnswers_(config,{...answer,current_schedule:['resis:99999']}));
 assert.throws(()=>sandbox.validateStudentAnswers_(config,{...answer,admin:true}));
 assert.throws(()=>sandbox.validateStudentAnswers_(config,{...answer,course:'999'}));
});
test('student IDs require nine ASCII digits',()=>{
 for(const id of ['12345678','1234567890','١٢٣٤٥٦٧٨٩','12345678a'])assert.throws(()=>sandbox.validateStudentAnswers_(config,{...answer,student_id:id}));
});
test('section changes require a held section included in the declared schedule',()=>{
 assert.throws(()=>sandbox.validateStudentAnswers_(config,{...answer,request_purpose:'section_change'}));
 assert.throws(()=>sandbox.validateStudentAnswers_(config,{...answer,request_purpose:'section_change',current_section:'3'}));
 const result=sandbox.validateStudentAnswers_(config,{...answer,request_purpose:'section_change',current_section:'3',requested_section:'2',current_schedule:['3']});
 assert.equal(result.answers.current_section,'3');
});
test('empty registration contradicting selected courses fails',()=>{
 assert.throws(()=>sandbox.validateStudentAnswers_(config,{...answer,schedule_status:'empty'}));
});
test('department schedule mode accepts a section change without a student timetable',()=>{
 const c={...config,fields:config.fields.filter(f=>!['current_schedule','schedule_status'].includes(f.name))};
 const a={student_id:'012345678',course:'1',request_purpose:'section_change',current_section:'3',requested_section:'2'};
 assert.equal(sandbox.validateStudentAnswers_(c,a).answers.current_section,'3');
});
test('any-section permission is explicit and mutually exclusive with a preferred CRN',()=>{
 const optIn={name:'any_section',label:'Any section',choices:[['yes','Yes'],['no','No']]};
 const form={...config,fields:[...config.fields,optIn]};
 assert.equal(sandbox.validateStudentAnswers_(form,answer).answers.any_section,'');
 assert.equal(sandbox.validateStudentAnswers_(form,{...answer,any_section:'yes'}).answers.any_section,'yes');
 assert.throws(()=>sandbox.validateStudentAnswers_(form,{...answer,any_section:'yes',requested_section:'2'}),/preferred CRN or accept any/);
 assert.throws(()=>sandbox.validateStudentAnswers_(form,{...answer,any_section:'no'}),/Choose the CRN/);
 assert.equal(sandbox.validateStudentAnswers_(form,{...answer,any_section:'no',requested_section:'2'}).answers.requested_section,'2');
});
test('university email domain checks do not accept suffix tricks',()=>{
 assert.equal(sandbox.isUniversityEmail_('test@mail.aub.edu',['mail.aub.edu']),true);
 assert.equal(sandbox.isUniversityEmail_('test@mail.aub.edu.evil.test',['mail.aub.edu']),false);
});

function service(){
 const values=new Map(),rows=[],emails=[];let locked=false;
 const lock={waitLock(){assert.equal(locked,false,'Locks must not be nested');locked=true;},releaseLock(){locked=false;}};
 const cache={get:k=>values.get(k)||null,put:(k,v)=>values.set(k,v),remove:k=>values.delete(k)};
 const ledger={appendRow:r=>rows.push(r),getRange(...args){
   if(args[0]==='A:A')return{createTextFinder:id=>({matchEntireCell(){return this;},findNext:()=>{const i=rows.findIndex(r=>r[0]===id);return i<0?null:{getRow:()=>i+2};}})};
   return{getValues:()=>[rows[args[0]-2]]};
 }};
 const book={getSheetByName:()=>ledger};
 const s=vm.createContext({BOOTSTRAP:{secret:'private-test-secret',term:'202720'},
 PropertiesService:{getScriptProperties:()=>({getProperty:()=> 'test-ledger'})},
 SpreadsheetApp:{openById:()=>book,flush(){}},
 LockService:{getScriptLock:()=>lock},CacheService:{getScriptCache:()=>cache},
 MailApp:{getRemainingDailyQuota:()=>100,sendEmail:m=>emails.push(m)},
 Utilities:{getUuid:()=>crypto.randomUUID(),DigestAlgorithm:{SHA_256:'sha256'},Charset:{UTF_8:'utf8'},
 computeDigest:(a,v)=>[...crypto.createHash('sha256').update(v).digest()],
 computeHmacSha256Signature:(v,k)=>[...crypto.createHmac('sha256',k).update(v).digest()]}
 });
 vm.runInContext(fs.readFileSync(path.join(__dirname,'../google-student-form/Rules.gs'),'utf8')+fs.readFileSync(path.join(__dirname,'../google-student-form/Code.gs'),'utf8'),s);
 s.config_=()=>({...config,version:'version1',accepting:true,email_domains:['mail.aub.edu'],schema:{},request_types:['capacity']});
 return{s,rows,emails};
}
test('verified submission saves to Google first, and retries retain one receipt',()=>{
 const {s,rows,emails}=service();const email='student@mail.aub.edu';
 const nonce=s.requestEmailCode('202720',email).nonce;
 const code=emails[0].body.match(/code is (\d{6})/)[1];
 const token=s.verifyEmailCode('202720',email,nonce,code).token;
 const receipt=crypto.randomUUID();
 assert.equal(s.submitStudentRequest('202720',answer,receipt,token,'version1').receipt,receipt);
 assert.equal(rows.length,1);const saved=JSON.parse(rows[0][4]);
 assert.equal(saved.email_verified,true);assert.equal(saved.resolved_schedule[0].crn,'21457');
 s.submitStudentRequest('202720',answer,receipt,token,'version1');assert.equal(rows.length,1);
 assert.throws(()=>s.submitStudentRequest('202720',answer,crypto.randomUUID(),'unverified','version1'));
 assert.throws(()=>s.verifyEmailCode('202720',email,nonce,code));
});
test('verification has a retry limit and cannot be reused for another semester',()=>{
 const {s,emails}=service();const email='student@mail.aub.edu';const nonce=s.requestEmailCode('202720',email).nonce;
 const code=emails[0].body.match(/code is (\d{6})/)[1];
 assert.throws(()=>s.requestEmailCode('202720',email));
 const wrong=code==='000000'?'111111':'000000';
 for(let i=0;i<5;i++)assert.throws(()=>s.verifyEmailCode('202720',email,nonce,wrong));
 assert.throws(()=>s.verifyEmailCode('202720',email,nonce,code));
});
test('closed or changed forms reject new saves',()=>{
 const {s,emails,rows}=service();const email='student@mail.aub.edu';const nonce=s.requestEmailCode('202720',email).nonce;
 const token=s.verifyEmailCode('202720',email,nonce,emails[0].body.match(/code is (\d{6})/)[1]).token;
 assert.throws(()=>s.submitStudentRequest('202720',answer,crypto.randomUUID(),token,'old-version'));
 const configFn=s.config_;s.config_=()=>({...configFn(),accepting:false});
 assert.throws(()=>s.submitStudentRequest('202720',answer,crypto.randomUUID(),token,'version1'));
 assert.equal(rows.length,0);
});

 test('department ID range accepts boundaries and rejects outside IDs',()=>{
 const c={...config,schema:{student_id_range:[201400000,202799999]}};
 for(const id of ['201400000','202799999'])assert.equal(sandbox.validateStudentAnswers_(c,{...answer,student_id:id}).answers.student_id,id);
 for(const id of ['201399999','202800000','012345678'])assert.throws(()=>sandbox.validateStudentAnswers_(c,{...answer,student_id:id}),/between/);
 });

test('public gateway exposes only existing student operations and keeps admin actions signed',()=>{
 const {s,rows,emails}=service();s.json_=v=>v;
 const post=body=>s.doPost({postData:{contents:JSON.stringify(body)}});
 const result=post({action:'student',method:'getPublicConfig',term:'202720',args:['202720']});
 assert.equal(result.ok,true);assert.equal(result.result.accepting,true);
 for(const method of ['responses','configure','constructor','__proto__']){
  assert.equal(post({action:'student',method,term:'202720',args:['202720']}).ok,false);
 }
 assert.equal(post({action:'configure',term:'202720'}).ok,false);
 assert.equal(post({action:'responses',term:'202720'}).ok,false);
 assert.equal(post({action:'student',method:'getPublicConfig',term:'202720',args:['202820']}).ok,false);
 assert.equal(post({action:'student',method:'submitStudentRequest',term:'202720',args:['202720',answer,crypto.randomUUID(),'unverified','version1']}).ok,false);
 assert.equal(rows.length,0);assert.equal(emails.length,0);
});

test('configuration verifies the exact HTML template before writing to Sheets', () => {
 const {s} = service();
 s.json_ = value => value;
 s.spreadsheet_ = () => assert.fail('Broken template must never configure the ledger');
 for (const missing of [true, false]) {
  s.HtmlService = {createTemplateFromFile(name) {
   assert.equal(name, 'Index');
   if (missing) throw new Error('No HTML file named Index was found');
   return {evaluate: () => ({getContent: () => '<html>Starter template</html>'})};
  }};
  const body = {
   action: 'configure', term: '202720', timestamp: String(Math.floor(Date.now() / 1000)),
   nonce: crypto.randomUUID(), data: '{}'
  };
  body.signature = s.signature_(s.canonicalBridgeText_(body));
  const result = s.doPost({postData: {contents: JSON.stringify(body)}});
  assert.equal(result.ok, false);
  assert.equal(result.error_code, missing ? 'INDEX_MISSING' : 'INDEX_INVALID');
 }
});

test('the deployed form renders Index.html for the chosen semester', () => {
 const {s} = service();
 const output = {
  getContent: () => '<form id="student-form"></form>',
  setTitle() {return this;},
  addMetaTag() {return this;}
 };
 s.HtmlService = {createTemplateFromFile(name) {
  assert.equal(name, 'Index');
  return {evaluate() {
   assert.equal(this.term, '202710');
   return output;
  }};
 }};
 assert.equal(s.doGet({parameter: {term: '202710'}}), output);
});
