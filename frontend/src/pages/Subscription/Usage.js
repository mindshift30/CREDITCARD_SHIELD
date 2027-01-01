import {useState} from 'react';
import {useAuth} from '../../context/AuthContext';
import {State,useLoad,useAction,Feedback} from '../Workspaces/WorkspacePages';

export const planName=code=>({free:'Free',professional:'Professional',enterprise_demo:'Enterprise Demo'})[code]||code;
export function PageButtons({offset,setOffset,count}){
 return <div className="actions"><button disabled={!offset} onClick={()=>setOffset(offset-10)}>Previous</button>
 <span>Page {offset/10+1}</span><button disabled={count<10} onClick={()=>setOffset(offset+10)}>Next</button></div>;
}

export default function Usage(){
 const auth=useAuth(), action=useAction();
 const [offset,setOffset]=useState(0);
 const [state]=useLoad('/usage?offset='+offset);
 function change(code){
  if(!window.confirm('Switch to '+planName(code)+'? This simulated change takes effect immediately. Monthly counts carry over.'))return;
  action.run(async()=>{
   await auth.call('/subscription',{method:'PATCH',body:{code}});
   await auth.loadWorkspaces();
  });
 }
 return <section><h1>Usage &amp; plan</h1><p>Simulation only. No payment information or charges.</p>
 <Feedback action={action}/><State state={state}>{u=><>
 <article className="info-card"><h2>{planName(u.code)} · {u.month} UTC</h2>
 <p>{u.events.toLocaleString()} / {u.limits.events_per_month.toLocaleString()} monthly transactions</p>
 <progress aria-label="Monthly transactions" max={u.limits.events_per_month} value={u.events}/>
 {u.events>=u.limits.events_per_month&&<p role="alert">Monthly quota reached. Change plan or wait for the next UTC month.</p>}
 <p>{u.api} accepted API transactions included · {u.members} / {u.limits.members} active members · {u.limits.workspaces} owned workspace limit</p>
 </article><h2>Simulate a plan change</h2><div className="cards">{u.plans.map(p=><article className="info-card" key={p.code}>
 <h3>{p.name}</h3><p>{p.limits.events_per_month.toLocaleString()} events per month · {p.limits.members} members · {p.limits.workspaces} workspace(s)</p>
 <p>{{free:'Baseline model',professional:'Rules, SHAP and reports',enterprise_demo:'Professional features, sandbox webhooks, model configuration and custom limits'}[p.code]}</p>
 <button disabled={action.busy||p.code===u.code} onClick={()=>change(p.code)}>{p.code===u.code?'Current plan':'Switch to '+p.name}</button></article>)}</div>
 <article className="info-card"><h2>Simulated invoices</h2>
 {!u.invoices.length&&<p>No simulated plan changes on this page.</p>}
 {u.invoices.map(i=><p key={i.id}>{new Date(i.created_at).toLocaleString()} · {planName(i.plan_change.from)} → {planName(i.plan_change.to)} · {i.amount} (simulated, no charge)</p>)}
 <PageButtons offset={offset} setOffset={setOffset} count={u.invoices.length}/></article>
 </>}</State></section>;
}

export function PlatformHealth(){
 const [state]=useLoad('/platform/health');
 return <State state={state}>{h=><p>API {h.api} · Database {h.database}</p>}</State>;
}

export function CustomLimits({org,reload}){
 const {call}=useAuth(),action=useAction();
 function save(e){
  e.preventDefault();
  const body=Object.fromEntries(Array.from(new FormData(e.target),([k,v])=>[k,Number(v)]));
  action.run(async()=>{await call('/platform/organisations/'+org.id+'/limits',{method:'PATCH',body,org:false});await reload();});
 }
 if(org.plan.code!=='enterprise_demo'||org.status!=='active')return null;
 return <details><summary>Enterprise Demo limits</summary><form onSubmit={save}>
 {Object.entries({members:'Members',workspaces:'Workspaces',events_per_month:'Monthly events'}).map(([key,label])=><label key={key}>{label}
 <input required type="number" name={key} min="1" max={{members:10000,workspaces:1000,events_per_month:10000000}[key]} defaultValue={org.plan.limits[key]}/></label>)}
 <button disabled={action.busy}>Save limits</button><Feedback action={action}/></form></details>;
}
