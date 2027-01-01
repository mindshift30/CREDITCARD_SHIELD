import {useAuth} from '../../context/AuthContext';
import {State,useLoad,useAction,Feedback} from '../Workspaces/WorkspacePages';

export function Reports(){
 const {call}=useAuth(), action=useAction();
 const [state,reload]=useLoad('/reports');
 function generate(e){
  e.preventDefault();
  const body=Object.fromEntries(new FormData(e.target));
  action.run(async()=>{await call('/reports',{method:'POST',body});await reload();});
 }
 function download(row){
  action.run(async()=>{
   const blob=await call('/reports/'+row.id,{download:true});
   const a=document.createElement('a');
   a.href=URL.createObjectURL(blob);
   a.download='simulated-'+row.filters.kind+'-'+row.id+'.'+row.filters.format;
   a.click();
   setTimeout(()=>URL.revokeObjectURL(a.href),1000);
  });
 }
 return <section><h1>Reports</h1><p>Simulated records by event or case creation date, inclusive UTC. Up to 5,000 records per report.</p>
 <Feedback action={action}/><State state={state}>{rows=><>
 <form className="info-card" onSubmit={generate}><div className="filter-grid">
 <label>Report type<select name="kind"><option value="transactions">Transactions</option><option value="cases">Cases</option></select></label>
 <label>Format<select name="format"><option value="csv">CSV</option><option value="pdf">PDF</option></select></label>
 <label>From<input type="date" name="start" required/></label><label>Through<input type="date" name="end" required/></label>
 </div><button disabled={action.busy}>Generate report</button></form>
 <h2>My recent reports</h2>{!rows.length&&<p>No saved reports yet.</p>}
 {rows.map(r=><article className="info-card" key={r.id}><strong>{r.filters.kind} · {r.filters.start} to {r.filters.end}</strong>
 <p>Generated {new Date(r.created_at).toLocaleString()}</p>
 <button disabled={action.busy} onClick={()=>download(r)}>Download {r.filters.format.toUpperCase()}</button></article>)}
 </>}</State></section>;
}

export function Settings(){
 const {call}=useAuth(), action=useAction();
 const [state,reload]=useLoad('/settings');
 function save(e){
  e.preventDefault();
  const f=new FormData(e.target);
  const thresholds=Object.fromEntries(['low','medium','high'].map(k=>[k,Number(f.get(k))]));
  const body={thresholds,customer_alerts:f.has('alerts'),analyst_reports:f.has('reports')};
  action.run(async()=>{await call('/settings',{method:'PUT',body});await reload();});
 }
 return <section><h1>Workspace settings</h1><Feedback action={action}/><State state={state}>{prefs=>
 <form onSubmit={save} className="info-card"><h2>Risk thresholds</h2>
 <p>Increasing upper limits for new simulated scores. Scores above the high limit are critical.</p>
 <div className="filter-grid">{['low','medium','high'].map(k=><label key={k}>{k} maximum
 <input type="number" min="0" max="99" required name={k} defaultValue={prefs.thresholds[k]}/></label>)}</div>
 <h2>Notifications and access</h2>
 <label><input type="checkbox" name="alerts" defaultChecked={prefs.customer_alerts}/> Show recent alerts on customer home</label>
 <label><input type="checkbox" name="reports" defaultChecked={prefs.analyst_reports}/> Allow analysts to generate and download their reports</label>
 <button disabled={action.busy}>Save settings</button></form>}</State></section>;
}
