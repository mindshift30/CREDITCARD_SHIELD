import {useState} from 'react';
import {Link,useNavigate} from 'react-router-dom';
import {useAuth} from '../../context/AuthContext';
import {State,useLoad,useAction,Feedback} from '../Workspaces/WorkspacePages';

function Activity({id,children}){
 return <Link to={'/app/transactions/'+id}>{children}</Link>;
}

export function CustomerHome({manage=false}){
 const [state,reload]=useLoad('/customer/home');
 const {call}=useAuth(), action=useAction();
 function update(card){
  action.run(async()=>{
   await call('/customer/cards'+(card?'/'+card.id:''),card?
    {method:'PATCH',body:{frozen:card.status==='active'}}:{method:'POST'});
   await reload();
  });
 }
 return <section><h1>{manage?'Card management':'Customer overview'}</h1>
 <Feedback action={action}/><State state={state}>{data=><>
 <article className="info-card"><h2>{data.name} · Fictional cards</h2>
 {data.cards.map(c=><div className="actions" key={c.id}><strong>•••• {c.last_four}</strong>
 <span>{c.status}</span>{manage&&<button disabled={action.busy} onClick={()=>update(c)}>
 {c.status==='active'?'Freeze':'Unfreeze'} (simulated)</button>}</div>)}
 {!data.cards.length&&<p>No cards yet.</p>}
 {manage?<><p>Frozen cards cannot receive new simulated transactions.</p>
 <button disabled={action.busy} onClick={()=>update()}>Create fictional card</button></>:<Link to="/app/cards">Manage cards</Link>}
 </article>
 {!manage&&<><article className="info-card"><h2>Monthly spending</h2><p>Simulated activity by currency, UTC</p>
 {!data.spending.length&&<p>No transactions yet.</p>}
 {data.spending.map(s=><div className="actions" key={s.month+s.currency}><span>{s.month}</span>
 <meter min="0" max={Math.max(1,...data.spending.filter(x=>x.currency===s.currency).map(x=>Number(x.amount)))} value={s.amount}/>
 <strong>{s.currency} {s.amount}</strong></div>)}</article>
 <article className="info-card"><h2>Recent alerts</h2>
 {data.alerts===null?<p>Notifications disabled by workspace policy.</p>:data.alerts.length?
 data.alerts.map(a=><p key={a.transaction_id+a.created_at}><Activity id={a.transaction_id}>{a.severity} · {new Date(a.created_at).toLocaleString()}</Activity></p>):<p>No recent alerts.</p>}
 </article></>}</>}</State></section>;
}

export function ReportActivity({id}){
 const {call}=useAuth(), action=useAction(), navigate=useNavigate();
 function send(event){
  event.preventDefault();
  const reason=event.target.elements.reason.value.trim();
  action.run(async()=>{
   await call('/customer/disputes',{method:'POST',body:{transaction_id:id,reason}});
   navigate('/app/disputes');
  });
 }
 return <form className="info-card" onSubmit={send}><h2>Report suspicious activity</h2>
 <label>Reason (fictional details only)<input name="reason" required pattern=".*\S.*" maxLength={300}/></label>
 <button disabled={action.busy}>Submit simulated dispute</button><Feedback action={action}/></form>;
}

export function Disputes(){
 const [state,reload]=useLoad('/customer/disputes');
 return <section><h1>Disputes</h1><button onClick={()=>reload()}>Refresh updates</button>
 <State state={state}>{rows=><>{!rows.length&&<p>Open a transaction to report suspicious activity.</p>}
 {rows.map(row=><article className="info-card" key={row.transaction_id}>
 <Activity id={row.transaction_id}>{row.currency} {row.amount} · {new Date(row.created_at).toLocaleString()}</Activity>
 <p>{row.reason}</p><strong>Simulated update · {row.status.replaceAll('_',' ')}</strong>
 </article>)}</>}</State></section>;
}

function History({person}){
 const [state]=useLoad('/customers/'+person.id);
 return <article className="info-card"><h2>{person.display_name}</h2><p>{person.synthetic_ref} · Latest 100 simulated transactions</p>
 <State state={state}>{rows=>rows.length?rows.map(r=><p key={r.id}><Activity id={r.id}>
 {new Date(r.event_time).toLocaleString()} · •••• {r.last_four} · {r.currency} {r.amount} · {r.risk_bucket}</Activity></p>):<p>No transactions.</p>}</State></article>;
}

export function Customers(){
 const [q,setQ]=useState(''),[person,setPerson]=useState(null);
 const [state]=useLoad('/customers?q='+encodeURIComponent(q));
 return <section><h1>Customers</h1><label>Search fictional name or reference
 <input type="search" maxLength={100} value={q} onChange={e=>{setPerson(null);setQ(e.target.value);}}/></label>
 <State state={state}>{rows=><div className="actions">{!rows.length&&<p>No matches.</p>}
 {rows.map(p=><button className="secondary" key={p.id} onClick={()=>setPerson(p)}>{p.display_name} · {p.synthetic_ref}</button>)}</div>}</State>
 {person&&<History key={person.id} person={person}/>}</section>;
}
