// No pairing key or response-export access is present in this public gateway.
const METHODS = {getPublicConfig: 1, requestEmailCode: 2, verifyEmailCode: 4, submitStudentRequest: 5};
const HEADERS = {
  'Cache-Control': 'no-store', 'X-Content-Type-Options': 'nosniff',
  'Referrer-Policy': 'same-origin', 'X-Frame-Options': 'DENY',
};
const json = (value, status = 200) => new Response(JSON.stringify(value), {
  status, headers: {...HEADERS, 'Content-Type': 'application/json; charset=utf-8'},
});

export function createGateway(html, upstream, upstreamFetch = fetch) {
  return {async fetch(request) {
    const url = new URL(request.url);
    if (url.pathname === '/' && (request.method === 'GET' || request.method === 'HEAD')) {
      return new Response(request.method === 'HEAD' ? null : html, {headers: {
        ...HEADERS, 'Content-Type': 'text/html; charset=utf-8',
        'Content-Security-Policy': "default-src 'self'; script-src 'self' 'unsafe-inline'; style-src 'self' 'unsafe-inline'; img-src 'self' data:; connect-src 'self'; frame-ancestors 'none'; base-uri 'self'; form-action 'self'",
      }});
    }
    if (url.pathname !== '/api/student') return json({ok:false,error:'Page not found.'}, 404);
    if (request.method !== 'POST') return json({ok:false,error:'Use POST.'}, 405);
    if (!request.headers.get('Content-Type')?.startsWith('application/json')) {
      return json({ok:false,error:'Use JSON.'}, 415);
    }
    if (request.headers.get('Origin') && request.headers.get('Origin') !== url.origin) {
      return json({ok:false,error:'Open the student form before continuing.'}, 403);
    }
    try {
      if (Number(request.headers.get('Content-Length')) > 64000) return json({ok:false,error:'Request too large.'}, 413);
      const reader = request.body?.getReader();
      if (!reader) return json({ok:false,error:'Missing request.'}, 400);
      const chunks = []; let size = 0;
      while (true) {
        const {done,value} = await reader.read(); if (done) break;
        size += value.byteLength;
        if (size > 64000) { await reader.cancel(); return json({ok:false,error:'Request too large.'}, 413); }
        chunks.push(value);
      }
      const raw = new Uint8Array(size); let offset = 0;
      for (const chunk of chunks) { raw.set(chunk,offset); offset += chunk.byteLength; }
      const body = JSON.parse(new TextDecoder().decode(raw));
      if (!Object.hasOwn(METHODS,body.method) || !Array.isArray(body.args)
          || body.args.length !== METHODS[body.method] || !/^\d{6}$/.test(body.args[0])) {
        return json({ok:false,error:'Invalid student action.'}, 400);
      }
      const response = await upstreamFetch(upstream, {
        method:'POST', headers:{'Content-Type':'application/json'}, redirect:'follow',
        body:JSON.stringify({action:'student',method:body.method,term:body.args[0],args:body.args}),
        signal:AbortSignal.timeout(45000),
      });
      if (!response.ok) throw new Error('Upstream unavailable');
      const result = await response.json();
      if (typeof result.ok !== 'boolean') throw new Error('Invalid upstream response');
      return json(result, result.ok ? 200 : 400);
    } catch {
      return json({ok:false,error:'The form service is unavailable. Your answers are still on this page. Try again.'}, 503);
    }
  }};
}
