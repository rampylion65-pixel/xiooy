import type { Next } from "hono";
import type { AppContext } from "../types";
export async function cors(c:AppContext,next:Next){const origin=c.req.header("Origin");if(origin&&origin!=="https://xiooy.com"&&origin!=="https://www.xiooy.com")return c.json({error:"Origin not allowed"},403);await next();c.header("Access-Control-Allow-Origin",origin||"https://xiooy.com");c.header("Vary","Origin");c.header("Access-Control-Allow-Headers","Content-Type");c.header("Access-Control-Allow-Methods","GET,POST,OPTIONS");}
