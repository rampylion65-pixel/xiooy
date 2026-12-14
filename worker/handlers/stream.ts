import type { AppContext } from "../types";
import { signedOracleFetch } from "../middleware/hmac";
export async function streamJob(c:AppContext){
  const id=c.req.param("id");
  const exists=await c.env.DB.prepare("SELECT id FROM jobs WHERE id=?").bind(id).first();
  if(!exists)return c.json({error:"Job not found."},404);
  const encoder=new TextEncoder();
  const stream=new ReadableStream({
    start(controller){
      let stopped=false;
      const tick=async()=>{
        if(stopped)return;
        try{
          const current=await c.env.DB.prepare("SELECT id,status,total,done,error FROM jobs WHERE id=?").bind(id).first<any>();
          if(!current){controller.close();stopped=true;return;}
          let state=current;
          if(!["done","error"].includes(current.status)){
            const response=await signedOracleFetch(c.env,`/jobs/${id}`,{method:"GET"});
            if(response.ok){
              const vm=await response.json<any>();
              await c.env.DB.prepare("UPDATE jobs SET status=?,total=?,done=?,zip_path=?,error=?,updated_at=? WHERE id=?")
                .bind(vm.status,vm.total||0,vm.done||0,vm.zip_path||null,vm.error||null,Math.floor(Date.now()/1000),id).run();
              state={...current,...vm};
            }
          }
          controller.enqueue(encoder.encode(`data: ${JSON.stringify(state)}\\n\\n`));
          if(["done","error"].includes(state.status)){controller.close();stopped=true;}
        }catch{
          if(!stopped)controller.enqueue(encoder.encode(": keepalive\\n\\n"));
        }
      };
      tick();
      const timer=setInterval(tick,1000);
      (controller as any)._timer=timer;
    },
    cancel(){ }
  });
  return new Response(stream,{headers:{"Content-Type":"text/event-stream","Cache-Control":"no-cache, no-transform","Connection":"keep-alive"}});
}
