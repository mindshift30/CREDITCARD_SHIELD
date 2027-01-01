import {useState} from 'react';
import {useAuth} from '../../context/AuthContext';
import {State,useLoad,useAction,Feedback} from '../Workspaces/WorkspacePages';
import {PageButtons} from '../Subscription/Usage';

function Once({value,clear}){
 return value?<div className="info-card one-time" role="status"><strong>Save this secret now. It is shown only once.</strong>
 <code>{value}</code><button type="button" onClick={clear}>Dismiss secret</button></div>:null;
}

function Keys(){
 const {call}=useAuth(),action=useAction();
 const [secret,setSecret]=useState('');
 const [state,reload]=useLoad('/api-keys');
 function create(e){
  e.preventDefault();
  const form=e.target, body=Object.fromEntries(new FormData(form));
  body.days=Number(body.days);
  action.run(async()=>{
   const result=await call('/api-keys',{method:'POST',body});
   setSecret(result.secret);form.reset();await reload();
  });
 }
 function revoke(row){
  if(window.confirm('Revoke '+row.name+' immediately?'))action.run(async()=>{
   await call('/api-keys/'+row.id,{method:'DELETE'});setSecret('');await reload();
  });
 }
 return <article className="info-card"><h2>API keys</h2>
 <form onSubmit={create}><div className="filter-grid">
 <label>Key name<input required name="name" maxLength={80} pattern="[a-zA-Z0-9 _.\-]+" placeholder="Demo importer"/></label>
 <label>Scope<select name="scope"><option value="ingest">Transaction ingestion only</option></select></label>
 <label>Expires in days<input required type="number" min="1" max="365" name="days" defaultValue="30"/></label></div>
 <button disabled={action.busy||!!secret}>Create API key</button></form>
 <Once value={secret} clear={()=>setSecret('')}/><Feedback action={action}/>
 <State state={state}>{keys=><>{!keys.length&&<p>No keys issued.</p>}{keys.map(k=><div key={k.id} className="key-row">
 <strong>{k.name}</strong><code>{k.prefix}</code><span>Ingest · {k.revoked_at?'Revoked':Date.parse(k.expires_at)<=Date.now()?'Expired':'Expires '+new Date(k.expires_at).toLocaleString()}</span>
 {!k.revoked_at&&<button className="secondary" disabled={action.busy} onClick={()=>revoke(k)}>Revoke</button>}</div>)}</>}</State></article>;
}

function Hooks(){
 const {call}=useAuth(),action=useAction();
 const [secret,setSecret]=useState(''),[offset,setOffset]=useState(0),[count,setCount]=useState(null);
 const [state,reload]=useLoad('/webhooks?offset='+offset);
 function mutate(path,method,body){
  action.run(async()=>{
   const result=await call('/webhooks'+path,{method,body});
   if(result.secret)setSecret(result.secret);
   if(result.processed!==undefined)setCount(result.processed);
   if(method==='DELETE')setSecret('');
   await reload();
  });
 }
 return <article className="info-card"><h2>Sandbox webhooks</h2>
 <p>Local simulation only. The events endpoint succeeds immediately. Retry returns a simulated 503 on the first attempt. No external traffic.</p>
 <p>Signatures use HMAC-SHA256 over the timestamp, a period and the raw JSON body. Deduplicate by event_id.</p>
 <Once value={secret} clear={()=>setSecret('')}/><Feedback action={action}/>
 <State state={state}>{data=><>
 {data.allowed.map(endpoint=>{
  const hook=data.hooks.find(h=>h.endpoint===endpoint&&h.state==='active');
  return <div className="key-row" key={endpoint}><code>{endpoint}</code>
  {hook?<button disabled={action.busy} onClick={()=>mutate('/'+hook.id,'DELETE')}>Disable</button>:
   <button disabled={action.busy||!!secret} onClick={()=>mutate('','POST',{endpoint})}>Enable {endpoint.split('/').pop()}</button>}</div>;
 })}
 <h3>Delivery history</h3><p>Run due attempts here or start the local worker. Retries wait 5 and 10 seconds.</p>
 <div className="actions"><button disabled={action.busy} onClick={()=>mutate('/process','POST')}>Run due deliveries</button>
 <button disabled={action.busy} onClick={()=>reload()}>Refresh history</button></div>
 {count!==null&&<p role="status">{count} attempts processed in the last run.</p>}
 {!data.deliveries.length&&<p>No deliveries here. Enable an endpoint and simulate a transaction.</p>}
 {data.deliveries.map(d=><details className="key-row" key={d.id}>
 <summary>{d.kind} · {d.state} · {d.endpoint.split('/').pop()} · {new Date(d.created_at).toLocaleString()}</summary>
 <code>{d.event_id}</code>
 {d.history.map((h,i)=><p key={i}>Attempt {i+1} · {new Date(h.at).toLocaleString()} · {h.error||'Sandbox HTTP '+h.status}</p>)}
 {d.state==='failed'&&<p role="alert">{d.error}</p>}
 {d.state==='pending'&&<p>Due {new Date(d.next_attempt).toLocaleString()}</p>}</details>)}
 <PageButtons offset={offset} setOffset={setOffset} count={data.deliveries.length}/>
 </>}</State></article>;
}

export default function Developer(){
 const {org}=useAuth();
 const [eventTime]=useState(()=>new Date().toISOString());
 const [catalog]=useLoad('/transactions/options');
 return <section className="developer"><h1>Developer portal</h1><p>Use fictional data only. Keep secrets out of logs and source control.</p>
 <Keys/><article className="info-card"><h2>Ingest a simulated transaction</h2>
 <p>POST /api/v1/transactions/ingest · JSON · X-API-Key header</p>
 <p>Use a new event_key for each event. Retry the identical body with the same key to avoid double counting.</p>
 <State state={catalog}>{c=>c.cards.length&&c.devices.length&&c.merchants.length?<pre>{JSON.stringify({
  event_key:'sim-'+Date.parse(eventTime),event_time:eventTime,card_id:c.cards[0].id,
  merchant_id:c.merchants[0].id,device_id:c.devices[0].id,amount:'25.00',currency:'INR',channel:'pos',location:'fictional-local'
 },null,2)}</pre>:<p>Prepare a fictional catalog in Simulator and ensure a card is active to see an example.</p>}</State></article>
 {org.plan.code==='enterprise_demo'?<Hooks/>:<p>Sandbox webhooks require Enterprise Demo.</p>}</section>;
}
