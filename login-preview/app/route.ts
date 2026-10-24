import { loginHTML } from "./login-html";
export function GET() { return new Response(loginHTML, {headers:{"Content-Type":"text/html; charset=utf-8","Cache-Control":"no-store"}}); }
