import {useState} from 'react';
import {Link} from 'react-router-dom';
import {useAuth} from '../../context/AuthContext';
import {State,useLoad} from '../Workspaces/WorkspacePages';

export default function Alerts(){
 const {call}=useAuth();const [unread,setUnread]=useState(false),[severity,setSeverity]=useState(''),[offset,setOffset]=useState(0),[busy,setBusy]=useState(false),[error,setError]=useState('');
 const q=new URLSearchParams({unread:String(unread),offset:String(offset),limit:'25'});if(severity)q.set('severity',severity);
 const [state,reload]=useLoad('/alerts?'+q);
 async function acknowledge(id){setBusy(true);setError('');try{await call('/alerts/'+id+'/acknowledge',{method:'PATCH'});await reload();}catch(e){setError(e.message);}finally{setBusy(false);}}
 return <section><h1>Alerts</h1><p className="muted">Simulated risk and scoring-system notifications.</p><div className="filter-grid"><label>Severity<select value={severity} onChange={e=>{setSeverity(e.target.value);setOffset(0);}}><option value="">All</option>{['critical','high','review'].map(s=><option key={s}>{s}</option>)}</select></label><label className="checkbox-line"><input type="checkbox" checked={unread} onChange={e=>{setUnread(e.target.checked);setOffset(0);}}/>Unread only</label></div>{error&&<p role="alert">{error}</p>}
 <State state={state}>{rows=><>{rows.length===0?<p>No matching alerts.</p>:<div className="table-wrap"><table><thead><tr><th>Notification</th><th>Severity</th><th>Created</th><th>Status</th><th>Related records</th><th>Action</th></tr></thead><tbody>{rows.map(a=><tr key={a.id}><td>{a.message}</td><td><span className={'risk '+a.severity}>{a.severity}</span></td><td>{new Date(a.created_at).toLocaleString()}</td><td>{a.acknowledged_at?'Acknowledged':'Unread'}</td><td><Link to={'/app/transactions/'+a.transaction_id}>Transaction</Link>{a.case_id&&<> ? <Link to={'/app/cases/'+a.case_id}>Case</Link></>}</td><td>{!a.acknowledged_at&&<button disabled={busy} onClick={()=>acknowledge(a.id)}>Acknowledge</button>}</td></tr>)}</tbody></table></div>}<div className="actions"><button className="secondary" disabled={!offset} onClick={()=>setOffset(n=>Math.max(0,n-25))}>Previous</button><span>Page {offset/25+1}</span><button className="secondary" disabled={rows.length<25} onClick={()=>setOffset(n=>n+25)}>Next</button></div></>}</State></section>;
}
