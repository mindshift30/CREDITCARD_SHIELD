let API_URL = (process.env.REACT_APP_API_URL || 'http://127.0.0.1:8000/api/v1').replace(/\/$/, '');

export async function fetchHealth(signal) {
  const response = await fetch(`${API_URL}/health`, { signal });
  if (response.status !== 200 && response.status !== 503) throw new Error('Health check failed');
  const data = await response.json();
  if (!['connected', 'unavailable'].includes(data.database)) throw new Error('Invalid health response');
  return data;
}

 // Match the local frontend hostname so the strict HttpOnly cookie remains same-site.
 if (typeof window !== 'undefined' && ['localhost','127.0.0.1'].includes(window.location.hostname)) {
   const parsed=new URL(API_URL,window.location.origin);
   if (['localhost','127.0.0.1'].includes(parsed.hostname)) {
      parsed.hostname=window.location.hostname;
      API_URL=parsed.href.replace(/\/$/,'');
   }
 }
 export async function request(path,{method='GET',body,token,org,signal,download=false}={}) {
   const headers={Accept:'application/json'};
   const form=typeof FormData!=='undefined'&&body instanceof FormData;
   if(body!==undefined&&!form)headers['Content-Type']='application/json';
   if(token)headers.Authorization='Bearer '+token;
   if(org)headers['X-Organisation-ID']=org;
   let response;try{response=await fetch(API_URL+path,{method,headers,credentials:'include',body:body===undefined?undefined:form?body:JSON.stringify(body),signal});}catch(error){if(error.name==='AbortError')throw error;throw new Error('Cannot reach CardShield. Check the local server and retry.');}
   if(download&&response.ok)return response.blob();
   const data=await response.json().catch(()=>({}));
   if(!response.ok){const error=new Error(typeof data.detail==='string'?data.detail:'Request failed ('+response.status+')');error.status=response.status;throw error;}
   return data;
 }

export function liveSocketUrl(){const url=new URL(API_URL+"/live/ws",window.location.origin);url.protocol=url.protocol==="https:"?"wss:":"ws:";return url.href;}
