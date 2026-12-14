import { useEffect, useRef } from "react";
declare global {
  interface Window {
    turnstileToken?: string;
    turnstile?: { render:(element:HTMLElement, options:Record<string,unknown>)=>string; reset:(id?:string)=>void; remove:(id:string)=>void };
  }
}
export function Turnstile(){
  const ref=useRef<HTMLDivElement>(null);
  const widget=useRef<string>();
  useEffect(()=>{
    const sitekey=import.meta.env.VITE_TURNSTILE_KEY as string|undefined;
    if(!sitekey||!ref.current)return;
    let cancelled=false;
    const render=()=>{
      if(cancelled||!ref.current||!window.turnstile||widget.current)return;
      widget.current=window.turnstile.render(ref.current,{sitekey,theme:"dark",
        callback:(token:string)=>{window.turnstileToken=token;},
        "expired-callback":()=>{window.turnstileToken=undefined;},
        "error-callback":()=>{window.turnstileToken=undefined;}
      });
    };
    if(window.turnstile)render();
    else {
      let script=document.querySelector<HTMLScriptElement>('script[data-xiooy-turnstile]');
      if(!script){script=document.createElement("script");script.src="https://challenges.cloudflare.com/turnstile/v0/api.js?render=explicit";script.async=true;script.defer=true;script.dataset.xiooyTurnstile="true";document.head.appendChild(script);}
      script.addEventListener("load",render,{once:true});
    }
    return ()=>{cancelled=true;if(widget.current&&window.turnstile)window.turnstile.remove(widget.current);widget.current=undefined;};
  },[]);
  if(!import.meta.env.VITE_TURNSTILE_KEY)return <p className="error">Security verification is not configured. Add VITE_TURNSTILE_KEY before using downloads.</p>;
  return <div className="turnstile-slot"><div ref={ref}/></div>;
}
