import { createRemoteJWKSet, jwtVerify, SignJWT } from 'jose';

export const GOOGLE_CLIENT_ID = '433391670658-594fs640r3gl208fqf2d4macbeqhecpg.apps.googleusercontent.com';
const keys = createRemoteJWKSet(new URL('https://www.googleapis.com/oauth2/v3/certs'));
const SESSION = '__Host-capsis_google_session';
const NONCE = '__Host-capsis_google_nonce';
const encoder = new TextEncoder();
const cookie = (name, value, age, strict = false) => `${name}=${value}; Path=/; HttpOnly; Secure; SameSite=${strict ? 'Strict' : 'Lax'}; Max-Age=${age}`;
const cookies = request => Object.fromEntries((request.headers.get('cookie') || '').split(';').map(s => s.trim().split(/=(.*)/s).slice(0, 2)));
const json = (data, status = 200) => new Response(JSON.stringify(data), { status, headers: { 'Content-Type': 'application/json', 'Cache-Control': 'no-store', 'Vary': 'Cookie', 'Cross-Origin-Resource-Policy': 'same-origin' } });

export async function verifyGoogle(token, nonce, keySet = keys) {
  const { payload } = await jwtVerify(token, keySet, {
    algorithms: ['RS256'], audience: GOOGLE_CLIENT_ID,
    issuer: ['https://accounts.google.com', 'accounts.google.com'], maxTokenAge: '1h',
    requiredClaims: ['sub', 'exp', 'iat', 'email', 'nonce'], clockTolerance: 5,
  });
  if (payload.nonce !== nonce || payload.email_verified !== true || typeof payload.sub !== 'string' || typeof payload.email !== 'string') throw new Error('Invalid Google identity');
  return { sub: payload.sub, email: payload.email, name: typeof payload.name === 'string' ? payload.name.slice(0, 200) : payload.email };
}

export async function handleGoogleAuth(request, env, verifier = verifyGoogle) {
  // Sites authenticates visitors before the app; Google never bypasses this boundary.
  const viewer = request.headers.get('oai-authenticated-user-id');
  if (!viewer) return json({ error: 'Sign in to access this private site first.' }, 401);
  const secret = env.GOOGLE_SESSION_SECRET;
  if (typeof secret !== 'string' || secret.length < 32) return json({ error: 'Google sign-in is temporarily unavailable.' }, 503);
  const sessionKey = encoder.encode(secret);
  const jar = cookies(request);
  if (request.method === 'GET') {
    let user = null;
    try {
      const { payload } = await jwtVerify(jar[SESSION], sessionKey, { algorithms: ['HS256'], issuer: 'capsis', audience: 'capsis-login', requiredClaims: ['sub', 'exp', 'viewer'] });
      if (payload.viewer === viewer) user = { sub: payload.sub, email: payload.email, name: payload.name };
    } catch { /* No valid app session. */ }
    const nonce = crypto.randomUUID() + crypto.randomUUID();
    const response = json({ clientId: GOOGLE_CLIENT_ID, nonce, user });
    response.headers.append('Set-Cookie', cookie(NONCE, nonce, 600, true));
    return response;
  }
  if (request.headers.get('origin') !== new URL(request.url).origin) return json({ error: 'Request could not be verified. Refresh and try again.' }, 403);
  if (request.method === 'DELETE') {
    const response = json({ signedOut: true });
    response.headers.append('Set-Cookie', cookie(SESSION, '', 0));
    response.headers.append('Set-Cookie', cookie(NONCE, '', 0, true));
    return response;
  }
  if (request.method !== 'POST') return json({ error: 'Method not allowed.' }, 405);
  if (!request.headers.get('content-type')?.startsWith('application/json')) return json({ error: 'JSON required.' }, 415);
  try {
    const raw = await request.text();
    if (raw.length > 16384) return json({ error: 'Request too large.' }, 413);
    const { credential, nonce } = JSON.parse(raw);
    if (typeof nonce !== 'string' || nonce !== jar[NONCE] || !/^[a-f0-9-]{72}$/.test(nonce) || typeof credential !== 'string' || credential.length > 12000) return json({ error: 'Sign-in expired. Refresh and try again.' }, 403);
    const user = await verifier(credential, nonce);
    const session = await new SignJWT({ email: user.email, name: user.name, viewer })
      .setProtectedHeader({ alg: 'HS256' }).setSubject(user.sub).setIssuer('capsis')
      .setAudience('capsis-login').setIssuedAt().setExpirationTime('8h').sign(sessionKey);
    const response = json({ user });
    response.headers.append('Set-Cookie', cookie(SESSION, session, 28800));
    response.headers.append('Set-Cookie', cookie(NONCE, '', 0, true));
    return response;
  } catch {
    return json({ error: 'Google sign-in could not be verified. Please try again.' }, 401);
  }
}
