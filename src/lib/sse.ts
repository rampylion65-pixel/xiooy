export function watchJob(id:string,onUpdate:(value:any)=>void,onError:()=>void){
  const source=new EventSource(`/api/jobs/${encodeURIComponent(id)}/stream`);
  source.onmessage=e=>{try{const v=JSON.parse(e.data);onUpdate(v);if(["done","error"].includes(v.status))source.close();}catch{}};
  source.onerror=()=>{source.close();onError();};
  return ()=>source.close();
}
