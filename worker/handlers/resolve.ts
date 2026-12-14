import type { AppContext } from "../types";
import { signedOracleFetch } from "../middleware/hmac";
import { parseYouTube } from "../youtube";
export async function resolveHandler(c:AppContext){const body=c.get("body") as any;let parsed;try{parsed=parseYouTube(body.url)}catch(e){return c.json({error:(e as Error).message},400)}try{const r=await signedOracleFetch(c.env,"/resolve",{method:"POST",body:JSON.stringify({url:parsed.url})});const data=await r.json();return c.json(data,r.status as any)}catch{return c.json({error:"The processing service is temporarily unavailable."},502)}}
