import { Hono } from "hono";
import { cors } from "./middleware/cors";
import { rateLimit } from "./middleware/ratelimit";
import { verifyTurnstile } from "./middleware/turnstile";
import { resolveHandler } from "./handlers/resolve";
import { thumbnailHandler } from "./handlers/thumbnail";
import { downloadHandler } from "./handlers/download";
import { createJob,getJob,zipJob } from "./handlers/jobs";
import { streamJob } from "./handlers/stream";
import type { Env, AppVariables } from "./types";
const app=new Hono<{Bindings:Env;Variables:AppVariables}>();
app.use("*",cors);
app.options("*",c=>c.body(null,204));
app.get("/api/health",c=>c.json({ok:true,service:"xiooy-api"}));
app.get("/api/thumbnail",thumbnailHandler);
app.post("/api/*",rateLimit,verifyTurnstile);
app.post("/api/resolve",resolveHandler);
app.post("/api/download",downloadHandler);
app.post("/api/jobs",createJob);
app.get("/api/jobs/:id",getJob);
app.get("/api/jobs/:id/stream",streamJob);
app.get("/api/jobs/:id/zip",zipJob);
app.notFound(c=>c.json({error:"Not found."},404));
export default {
  fetch: app.fetch,
  async scheduled(_event: ScheduledEvent, env: Env, _ctx: ExecutionContext) {
    const cutoff = Math.floor(Date.now()/1000) - 7200;
    await env.DB.prepare("UPDATE jobs SET status='error',error='Job expired after two hours',updated_at=? WHERE status NOT IN ('done','error') AND updated_at<?")
      .bind(Math.floor(Date.now()/1000),cutoff).run();
  }
};
