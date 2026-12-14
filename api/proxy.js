import {timingSafeEqual} from 'node:crypto';
export default async function handler(req,res){
  res.setHeader('Cache-Control','no-store');
  if(req.method!=='POST') return res.status(405).json({error:'POST required'});
  const expected=process.env.ADMIN_KEY||'', actual=String(req.headers.authorization||'').replace(/^Bearer /,'');
  if(!expected||Buffer.byteLength(expected)!==Buffer.byteLength(actual)||!timingSafeEqual(Buffer.from(expected),Buffer.from(actual))) return res.status(401).json({error:'Unauthorized'});
  if(!process.env.WORKER_URL||!process.env.WORKER_KEY) return res.status(503).json({error:'Configure WORKER_URL and WORKER_KEY in Vercel'});
  try {const r=await fetch(process.env.WORKER_URL,{method:'POST',headers:{'Content-Type':'application/json','Authorization':`Bearer ${process.env.WORKER_KEY}`},body:JSON.stringify(typeof req.body==='string'?JSON.parse(req.body):req.body),signal:AbortSignal.timeout(50000)});res.status(r.status).send(await r.text());} catch {res.status(502).json({error:'Worker unavailable or timed out. Check Modal dashboard.'});}
}
