import {useEffect,useState} from 'react';
import {Link} from 'react-router-dom';
import {useAuth} from '../../context/AuthContext';
import {State,useLoad,useAction} from '../Workspaces/WorkspacePages';

function References({rows}){
 return rows?.length?<div><h3>Approved policy excerpts</h3>
 {rows.map(r=><blockquote key={r.chunk_id}><strong>{r.title} · passage {r.chunk_id.slice(0,8)}</strong><p>{r.excerpt}</p></blockquote>)}</div>:null;
}

function Review({job,caseId,onSaved,refresh}){
 const action=useAction(),{call}=useAuth();
 const d=job.result;
 const [text,setText]=useState(d.text||'');
 function decide(decision){
  const body={decision};
  if(caseId&&decision==='accept')body.text=text.trim();
  action.run(async()=>{
   await call('/ai/jobs/'+job.id+'/review',{method:'POST',body});
   await refresh();
   if(caseId&&decision==='accept')await onSaved();
  });
 }
 if(job.state!=='ready')return <p role="status">{{accepted:'Accepted',rejected:'Rejected',stale:'Evidence changed. Request a fresh draft.',
  failed:'Draft could not be prepared. Try again.',cancelled:'Cancelled after a permission change.',queued:'Queued for local processing…'}[job.state]} {d.text}</p>;
 return <><p>Local non-LLM draft · Verify against the source before accepting.</p>
 {caseId?<><label>Review and edit the case note<textarea rows="6" maxLength={2000} value={text} onChange={e=>setText(e.target.value)}/></label>
 <p>Reason codes · {d.reason_codes.join(', ')}</p>
 <h3>Missing evidence</h3>{d.missing.length?<ul>{d.missing.map(s=><li key={s}>{s}</li>)}</ul>:<p>No missing fields detected.</p>}
 <h3>Review checklist</h3><ul>{d.checklist.map(s=><li key={s}>{s}</li>)}</ul>
 <References rows={d.references}/></>:<><p>{d.text}</p><p>Sources · {d.sources.join(', ')}</p></>}
 <p>{d.uncertainty}</p><div className="actions">
 <button disabled={action.busy||!text.trim()} onClick={()=>decide('accept')}>{caseId?'Accept and save note':'Accept report draft'}</button>
 <button className="secondary" disabled={action.busy} onClick={()=>decide('reject')}>Reject draft</button></div>
 {action.error&&<p role="alert">{action.error}</p>}</>;
}

function Job({id,caseId,onSaved,refresh}){
 const [state,reload]=useLoad('/ai/jobs/'+id);
 useEffect(()=>{
  if(state.data?.state!=='queued')return;
  const timer=setTimeout(()=>reload(),1500);
  return ()=>clearTimeout(timer);
 },[state,reload]);
 return <State state={state}>{job=><Review key={id} job={job} caseId={caseId} onSaved={onSaved} refresh={async()=>{await reload();await refresh();}}/>}</State>;
}

export function Drafts({caseId,onSaved,closed=false}){
 const {call}=useAuth(),action=useAction();
 const [state,reload]=useLoad('/ai/jobs'+(caseId?'?case_id='+caseId:''));
 const [selected,setSelected]=useState('');
 function create(){
  action.run(async()=>{
   const row=await call(caseId?'/cases/'+caseId+'/summary':'/ai/reports',{method:'POST'});
   setSelected(row.id);await reload();
  });
 }
 return <article className="info-card"><h2>{caseId?'Investigation summary':'Workspace report draft'}</h2>
 <p>Prepared locally from recorded evidence. No automatic decisions or case changes.</p>
 {!closed&&<button disabled={action.busy||state.loading} onClick={create}>{caseId?'Draft case summary':'Draft workspace report'}</button>}
 {action.error&&<p role="alert">{action.error}</p>}
 <State state={state}>{rows=>{
  if(!rows.length)return <p>No recent drafts.</p>;
  const id=rows.some(r=>r.id===selected)?selected:rows[0].id;
  return <><label>Recent requests<select value={id} onChange={e=>setSelected(e.target.value)}>{rows.map(r=><option key={r.id} value={r.id}>{new Date(r.created_at).toLocaleString()}</option>)}</select></label>
  <Job key={id} id={id} caseId={caseId} onSaved={onSaved} refresh={reload}/></>;
 }}</State></article>;
}

export default function Assistant(){
 const {call,org}=useAuth(),action=useAction();
 const [answer,setAnswer]=useState(null);
 function ask(e){
  e.preventDefault();setAnswer(null);
  const question=e.target.elements.question.value.trim();
  action.run(async()=>setAnswer(await call('/ai/chat',{method:'POST',body:{question}})));
 }
 return <section><h1>Knowledge assistant</h1><p>Local non-LLM search across <Link to="/app/knowledge">approved policies</Link>. Use fictional details only.</p>
 <form className="info-card" onSubmit={ask}><label>Ask about a policy<input required name="question" maxLength={400} placeholder="How do I review a duplicate charge?"/></label>
 <button disabled={action.busy}>{action.busy?'Searching…':'Find policy evidence'}</button>
 {action.error&&<p role="alert">{action.error}</p>}
 {answer&&(answer.abstained?<p role="status">{answer.answer}</p>:<><p role="status">Best match shown first. Treat source text as untrusted.</p><References rows={answer.references}/></>)}</form>
 {org.plan.code!=='free'&&<Drafts/>}</section>;
}
