import {useEffect,useRef,useState} from 'react';
import {Link} from 'react-router-dom';
import {useAuth} from '../../context/AuthContext';
import {liveSocketUrl} from '../../services/api';

export function mergeEvents(previous,incoming){
 const byId=new Map(previous.map(e=>[e.id,e]));
 for(const e of incoming)if(e&&typeof e.id==='string'&&typeof e.sequence==='string'&&/^\d+$/.test(e.sequence))byId.set(e.id,e);
 return [...byId.values()].sort((a,b)=>BigInt(a.sequence)>BigInt(b.sequence)?-1:BigInt(a.sequence)<BigInt(b.sequence)?1:0).slice(0,200);
}
export default function LiveMonitor(){const {org}=useAuth();return <Monitor key={org?.id} orgId={org?.id}/>;}
function Monitor({orgId}){
 const {call}=useAuth();const [events,setEvents]=useState([]),[paused,setPaused]=useState(false),[status,setStatus]=useState('Connecting'),[retry,setRetry]=useState(0);
 const cursor=useRef(null);
 useEffect(()=>{
  if(paused||!orgId)return;
  let cancelled=false,socket=null,timer=null,attempt=0;
  function schedule(){if(cancelled)return;setStatus('Reconnecting');timer=setTimeout(connect,Math.min(1000*2**attempt++,10000));}
  async function connect(){
   if(cancelled)return;setStatus('Connecting');
   try{
    const {ticket}=await call('/live/authorize',{method:'POST'});
    if(cancelled)return;
    const ws=new WebSocket(liveSocketUrl());socket=ws;
    ws.onopen=()=>{if(!cancelled)ws.send(JSON.stringify({ticket,after:cursor.current}));};
    ws.onmessage=e=>{
     if(cancelled||socket!==ws)return;
     try{const d=JSON.parse(e.data);if(d.type!=='events'||!Array.isArray(d.events)||typeof d.cursor!=='string'||!/^\d+$/.test(d.cursor))throw Error('Invalid stream');
      if(cursor.current!==null&&BigInt(d.cursor)<BigInt(cursor.current))throw Error('Cursor moved backwards');
      setEvents(previous=>mergeEvents(previous,d.events));cursor.current=d.cursor;attempt=0;setStatus('Connected');
     }catch{ws.close();setStatus('Invalid stream; reconnecting');}
    };
    ws.onerror=()=>{if(!cancelled)setStatus('Connection interrupted');};
    ws.onclose=e=>{if(cancelled||socket!==ws)return;socket=null;if([4400,4403].includes(e.code)){setStatus('Stream access denied or cursor invalid');return;}schedule();};
   }catch(e){if(cancelled)return;if([401,403,404].includes(e.status)){setStatus('Stream access denied');return;}schedule();}
  }
  connect();
  return ()=>{cancelled=true;clearTimeout(timer);if(socket){socket.onopen=null;socket.onmessage=null;socket.onclose=null;socket.onerror=null;socket.close();}};
 },[call,orgId,paused,retry]);
 return <section><h1>Live monitor</h1><p className="muted">Saved fictional transactions only, latest 200 displayed. Pause preserves your cursor; reconnect replays missed events without duplicates.</p>
 <div className="actions"><strong role="status">{paused?'Paused':status}</strong><button onClick={()=>setPaused(p=>!p)}>{paused?'Resume':'Pause'}</button><button className="secondary" disabled={paused} onClick={()=>setRetry(r=>r+1)}>Reconnect</button></div>
 <article className="info-card"><h2>Latest saved events</h2>{events.length?<div className="table-wrap"><table><thead><tr><th>Event</th><th>Event time</th><th>Merchant</th><th>Amount</th><th>Risk</th><th>Simulated decision</th></tr></thead><tbody>{events.map(e=><tr key={e.id}><td><Link to={'/app/transactions/'+e.id}>{e.event_key}</Link></td><td>{new Date(e.event_time).toLocaleString()}</td><td>{e.merchant}</td><td>{e.currency} {e.amount}</td><td><span className={'risk '+e.risk_bucket}>{e.risk_bucket}</span></td><td>{e.suggested_action.replaceAll('_',' ')}</td></tr>)}</tbody></table></div>:<p>No saved events received yet.</p>}</article></section>;
}
