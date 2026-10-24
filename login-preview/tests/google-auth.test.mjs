import test from 'node:test';
import assert from 'node:assert/strict';
import { generateKeyPair, exportJWK, createLocalJWKSet, SignJWT } from 'jose';
import { verifyGoogle, handleGoogleAuth, GOOGLE_CLIENT_ID } from '../lib/google-auth.mjs';

const pair = await generateKeyPair('RS256');
const jwk = await exportJWK(pair.publicKey); jwk.kid = 'test';
const keySet = createLocalJWKSet({keys:[jwk]});
const nonce = crypto.randomUUID() + crypto.randomUUID();
const env = {GOOGLE_SESSION_SECRET:'test-only-session-secret-with-at-least-32-characters'};
const user = {sub:'google-user-1',email:'test@example.test',name:'Test User'};
const valid = {sub:user.sub,email:user.email,email_verified:true,name:user.name,nonce};
function token(overrides = {}) {
  return new SignJWT({...valid,...overrides}).setProtectedHeader({alg:'RS256',kid:'test'})
    .setIssuer(overrides.iss || 'https://accounts.google.com').setAudience(overrides.aud || GOOGLE_CLIENT_ID)
    .setIssuedAt().setExpirationTime(overrides.exp || '5m').sign(pair.privateKey);
}
const url = 'https://capsis.example/api/auth/google';
function req(method='GET', body, extra={}) {
  return new Request(url,{method,headers:{'oai-authenticated-user-id':'viewer-1',origin:'https://capsis.example','content-type':'application/json',...extra},...(body ? {body:JSON.stringify(body)} : {})});
}
test('Google signature, audience, issuer, expiry, nonce and verified email are required', async () => {
  assert.deepEqual(await verifyGoogle(await token(),nonce,keySet),user);
  for (const bad of [{aud:'another-app'},{iss:'https://attacker.example'},{exp:1},{nonce:'wrong'},{email_verified:false}]) {
    await assert.rejects(verifyGoogle(await token(bad),nonce,keySet));
  }
  const t = await token();
  await assert.rejects(verifyGoogle(t.slice(0,-20)+'00000000000000000000',nonce,keySet));
});
test('platform identity, same-origin and nonce are enforced before token verification',async()=>{
  let called = false;
  const verifier = async()=>{called=true;return user;};
  assert.equal((await handleGoogleAuth(req('GET',null,{'oai-authenticated-user-id':''}),env,verifier)).status,401);
  assert.equal((await handleGoogleAuth(req('POST',{nonce,credential:'test'},{origin:'https://other.example'}),env,verifier)).status,403);
  assert.equal((await handleGoogleAuth(req('POST',{nonce,credential:'test'}),env,verifier)).status,403);
  assert.equal(called,false);
});
test('verified login establishes a secure session bound to the Sites viewer; logout clears it',async()=>{
  const initial = await handleGoogleAuth(req(),env);
  const config = await initial.json();
  assert.equal(config.clientId,GOOGLE_CLIENT_ID);
  assert.equal(config.user,null);
  const nonceCookie=initial.headers.getSetCookie()[0].split(';')[0];
  const response=await handleGoogleAuth(req('POST',{nonce:config.nonce,credential:'test'},{cookie:nonceCookie}),env,async()=>user);
  assert.equal(response.status,200);
  const session=response.headers.getSetCookie().find(c=>c.startsWith('__Host-capsis_google_session='));
  assert.match(session,/HttpOnly; Secure; SameSite=Lax/);
  const saved=session.split(';')[0];
  assert.deepEqual((await (await handleGoogleAuth(req('GET',null,{cookie:saved}),env)).json()).user,user);
  assert.equal((await (await handleGoogleAuth(req('GET',null,{cookie:saved,'oai-authenticated-user-id':'other-viewer'}),env)).json()).user,null);
  assert.equal((await (await handleGoogleAuth(req('GET',null,{cookie:saved+'tampered'}),env)).json()).user,null);
  const out=await handleGoogleAuth(req('DELETE'),env);
  assert.ok(out.headers.getSetCookie().every(c=>c.includes('Max-Age=0')));
});
test('bad Google credentials never create a session',async()=>{
  const r=await handleGoogleAuth(req('POST',{nonce,credential:'forged'},{cookie:`__Host-capsis_google_nonce=${nonce}`}),env,async()=>{throw new Error('forged');});
  assert.equal(r.status,401);
  assert.equal(r.headers.getSetCookie().length,0);
});
