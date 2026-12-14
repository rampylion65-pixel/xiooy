const API = import.meta.env.VITE_API_BASE || "";
export type ResolveResult = { video_id?:string; title?:string; author?:string; thumbnail?:string; duration?:number|null; is_playlist:boolean; playlist_count?:number; playlist_preview?:{id:string;title:string}[]; available?:boolean; reason?:string; note?:string };
async function post<T>(path:string, body:Record<string,unknown>):Promise<T>{
  const token = window.turnstileToken;
  if (!token) throw new Error("Complete the security check before continuing.");
  const r=await fetch(`${API}/api/${path}`,{method:"POST",headers:{"Content-Type":"application/json"},body:JSON.stringify({...body,turnstile_token:token})});
  const data = await r.json() as T & { error?: string };
  window.turnstileToken = undefined;
  window.turnstile?.reset();
  if (!r.ok) throw new Error(data.error || "Request failed.");
  return data;
}
export const api = {
  resolve:(url:string)=>post<ResolveResult>("resolve",{url}),
  download:async(url:string,format:"mp3"|"mp4"|"thumb")=>{
    const token=window.turnstileToken;
    if(!token)throw new Error("Complete the security check before continuing.");
    const r=await fetch(`${API}/api/download`,{method:"POST",headers:{"Content-Type":"application/json"},body:JSON.stringify({url,format,turnstile_token:token})});
    window.turnstileToken=undefined;window.turnstile?.reset();
    if(!r.ok){const d = await r.json().catch(() => ({})) as { error?: string };
      throw new Error(d.error || "Download failed.");}
    const blob=await r.blob();const objectUrl=URL.createObjectURL(blob);
    const a=document.createElement("a");a.href=objectUrl;a.download=format==="mp3"?"xiooy-audio.mp3":format==="mp4"?"xiooy-video.mp4":"xiooy-thumbnail.jpg";document.body.appendChild(a);a.click();a.remove();URL.revokeObjectURL(objectUrl);
  },
  createJob:(url:string,format:"mp3"|"mp4")=>post<{job_id:string}>("jobs",{url,format}),
  status: async (id: string): Promise<{ status: string; total: number; done: number; error?: string }> => {
    const r = await fetch(`${API}/api/jobs/${encodeURIComponent(id)}`);
    if (!r.ok) throw new Error("Job not found.");
    return await r.json() as { status: string; total: number; done: number; error?: string };
  },
  zip:(id:string)=>`${API}/api/jobs/${encodeURIComponent(id)}/zip`
};
