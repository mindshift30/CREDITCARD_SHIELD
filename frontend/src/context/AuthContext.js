import { createContext, useCallback, useContext, useEffect, useRef, useState } from 'react';
import { request } from '../services/api';

const AuthContext = createContext(null);
export const useAuth = () => useContext(AuthContext);
export function AuthProvider({children}) {
  const [session,setSession]=useState(null);
  const [offline,setOffline]=useState(false);
  const [ready,setReady]=useState(false);
  const [workspaces,setWorkspaces]=useState([]);
  const [org,setOrg]=useState(null);
  const [workspaceError,setWorkspaceError]=useState('');
  const [workspaceReady,setWorkspaceReady]=useState(false);
  const token=useRef(null), refreshPromise=useRef(null), userId=useRef(null), loadVersion=useRef(0);
  const apply=useCallback(data=>{
    const next=data?.user?.id || null;
    if(next!==userId.current){
      userId.current=next;loadVersion.current++;setWorkspaceReady(false);setWorkspaces([]);setOrg(null);
    }
    token.current=data?.access_token || null;setSession(data || null);
  },[]);
  const refresh=useCallback(()=>{
    if (!refreshPromise.current) refreshPromise.current=request('/auth/refresh',{method:'POST'}).then(data=>{apply(data);return data;}).catch(e=>{apply(null);throw e;}).finally(()=>{refreshPromise.current=null;});
    return refreshPromise.current;
  },[apply]);
  useEffect(()=>{refresh().catch(e=>setOffline(e?.message?.startsWith("Cannot reach CardShield")===true)).finally(()=>setReady(true));},[refresh]);
  const call=useCallback(async(path,options={})=>{
    try{return await request(path,{...options,token:token.current,org:options.org===false?null:org?.id});}
    catch(e){if(e.status!==401||!token.current)throw e; const data=await refresh();return request(path,{...options,token:data.access_token,org:options.org===false?null:org?.id});}
  },[org?.id,refresh]);
  const loadWorkspaces=useCallback(async()=>{
    const generation=++loadVersion.current;
    setWorkspaceReady(false);setWorkspaceError('');
    if (!token.current){setWorkspaces([]);setOrg(null);setWorkspaceReady(true);return;}
    try{
      let rows;
      try{rows=await request('/organisations',{token:token.current});}
      catch(e){if(e.status!==401)throw e;const data=await refresh();rows=await request('/organisations',{token:data.access_token});}
      if(generation!==loadVersion.current)return;
      setWorkspaces(rows);setOrg(previous=>rows.find(x=>x.id===previous?.id)||rows[0]||null);
    }catch(e){if(generation===loadVersion.current)setWorkspaceError(e.message);}
    finally{if(generation===loadVersion.current)setWorkspaceReady(true);}
  },[refresh]);
  useEffect(()=>{loadWorkspaces();},[session?.user?.id,loadWorkspaces]);
  async function signIn(path,body){const data=await request(path,{method:'POST',body});apply(data);return data;}
  async function logout(){await call('/auth/logout',{method:'POST',org:false});apply(null);setOrg(null);setWorkspaces([]);}
  function dropSession(){apply(null);setOrg(null);setWorkspaces([]);}
  const role=session?.user?.is_platform_admin?'platform_admin':org?.role;
  if(offline)return <main className="site"><h1>CardShield is offline</h1><p role="alert">Cannot reach the local server. Start CardShield and try again.</p><button onClick={()=>window.location.reload()}>Retry connection</button></main>;
  return <AuthContext.Provider value={{session,ready,workspaces,org,role,workspaceReady,workspaceError,call,signIn,logout,dropSession,loadWorkspaces,selectOrg:id=>setOrg(workspaces.find(x=>x.id===id)||null)}}>{children}</AuthContext.Provider>;
}
