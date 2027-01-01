import {useState} from 'react';
import {State,useLoad,useAction,Feedback} from '../Workspaces/WorkspacePages';
import {useAuth} from '../../context/AuthContext';

const pct=v=>(100*v).toFixed(1)+'%';
const locations=[['fictional-local','Local',110,85],['fictional-new','New',320,150],['fictional-remote','Remote',530,70]];
function Geography({places}){
 return <article className="info-card"><h2>Geographic insights</h2>
 <p>Fictional regions only. Positions are illustrative. Flags count simulated holds and urgent reviews. Location alone cannot establish fraud.</p>
 <svg viewBox="0 0 640 225" role="img" aria-label="Fictional regional activity">
 <path d="M18 70L94 12 213 47 267 100 222 185 95 177 21 145Z M220 48L378 24 435 86 394 197 224 184 270 100Z M380 24L543 12 625 69 569 176 395 197 439 86Z" fill="#193b4a" stroke="#478793"/>
 {locations.map(([key,name,x,y])=><g key={key} transform={'translate('+x+' '+y+')'}>
 <circle r={6+Math.sqrt(places[key].total)*2} fill="#55dfb8" opacity={places[key].total?0.85:0.15}/>
 <text textAnchor="middle" y="-38" fill="white">{name}</text>
 <text textAnchor="middle" y="49" fill="white">{places[key].flags} flags / {places[key].total} events</text></g>)}</svg>
 <p>Unknown or missing location · {places.unknown.total} events · {places.unknown.flags} flags</p>
 </article>;
}

function Network({graph}){
 const [selected,setSelected]=useState(null);
 const points={};
 ['Merchant','Card','Device'].forEach((kind,index)=>{
  const group=graph.nodes.filter(n=>n.kind===kind);
  group.forEach((n,i)=>{points[n.id]={x:110+index*250,y:180+(i-(group.length-1)/2)*70};});
 });
 const nodes=Object.fromEntries(graph.nodes.map(n=>[n.id,n]));
 const edges=graph.edges.filter(e=>!selected||[e.source,e.target].includes(selected));
 return <article className="info-card"><h2>Transaction network</h2>
 <p>Up to five most active cards, merchants and devices per group. Line width reflects shared transactions. Links show activity, not culpability.</p>
 <label>Highlight connections<select value={selected||''} onChange={e=>setSelected(e.target.value||null)}><option value="">All visible nodes</option>
 {graph.nodes.map(n=><option key={n.id} value={n.id}>{n.label}</option>)}</select></label>
 <div className="table-wrap"><svg viewBox="0 0 720 360" style={{minWidth:620}} role="img" aria-label="Connections between fictional cards, merchants and devices">
 {graph.edges.map(e=><line key={e.source+e.target} x1={points[e.source].x} y1={points[e.source].y} x2={points[e.target].x} y2={points[e.target].y}
 stroke="#55dfb8" opacity={edges.includes(e)?.8:.1} strokeWidth={Math.min(9,1+Math.sqrt(e.count))}/>)}
 {graph.nodes.map(n=><g key={n.id} transform={'translate('+points[n.id].x+' '+points[n.id].y+')'}>
 <rect x="-93" y="-20" width="186" height="40" rx="10" fill="#173747" stroke={n.id===selected?'white':'#448987'}/>
 <text textAnchor="middle" y="5" fill="white" fontSize="14">{n.label} · {n.count}</text></g>)}</svg></div>
 <details><summary>Connection counts ({edges.length})</summary>{edges.map(e=><p key={e.source+e.target}>{nodes[e.source].label} → {nodes[e.target].label} · {e.count}</p>)}</details></article>;
}

function Drift({data}){
 return <article className="info-card"><h2>Distribution drift</h2>
 <p>Verified case labels · {data.verified} / {data.sample}. Unreviewed activity cannot establish model accuracy.</p>
 {data.window<20?<p>Insufficient history. At least 40 events are needed for two windows of 20.</p>:<>
 <p>Latest {data.window} events versus the preceding {data.window}. Total variation ranges from 0% for identical distributions to 100% for no overlap. No automatic retraining.</p>
 {Object.entries(data.drift).map(([key,d])=><div key={key}><h3>{key==='channel'?'Channel':'Risk band'} · {pct(d.distance)}</h3>
 <table><thead><tr><th>Group</th><th>Earlier</th><th>Recent</th></tr></thead><tbody>
 {d.bins.map(b=><tr key={b.label}><td>{b.label}</td><td>{b.prior}</td><td>{b.recent}</td></tr>)}</tbody></table></div>)}</>}
 </article>;
}

export function Autoencoder(){
 const auth=useAuth(),action=useAction();
 const [state,reload]=useLoad('/autoencoder');
 function change(model){
  if(!window.confirm(model.enabled?'Disable optional reconstruction checks?':'Approve this version for separate anomaly checks on new transactions?'))return;
  action.run(async()=>{await auth.call('/autoencoder',{method:'PUT',body:{revision:model.enabled?null:model.revision}});await reload();});
 }
 return <article className="info-card"><h2>Autoencoder · reconstruction error</h2>
 <p>Independent anomaly signal. It never changes the risk score or simulated decision.</p><Feedback action={action}/>
 <State state={state}>{model=>{
  const m=model.metrics;
  if(!m)return <p>No verified local artifact available. Run the offline synthetic training command in the README.</p>;
  return <><h3>{m.version} · {model.enabled?'Enabled':'Disabled'}</h3>
  <p>{m.fit_rows.toLocaleString()} legitimate training examples · {m.threshold_method} · {m.threshold.toFixed(5)}</p>
  <p>Held-out synthetic events · {m.distribution.test.rows} total, {m.distribution.test.fraud} fraud labels, {m.false_positives} false positives</p>
  <p>Precision {pct(m.precision)} · Recall {pct(m.recall)} · F1 {m.f1.toFixed(3)} · PR-AUC {m.pr_auc.toFixed(3)} · ROC-AUC {m.roc_auc.toFixed(3)} · p95 {m.single_row_p95_ms.toFixed(2)} ms</p>
  {auth.role==='organisation_admin'&&auth.org.plan.code==='enterprise_demo'&&<button disabled={action.busy} onClick={()=>change(model)}>{model.enabled?'Disable autoencoder':'Approve separate anomaly checks'}</button>}</>;
 }}</State></article>;
}

export default function Intelligence(){
 const [state,reload]=useLoad('/intelligence');
 return <section><h1>Network &amp; drift</h1><button disabled={state.loading} onClick={()=>reload()}>Refresh analysis</button>
 <State state={state}>{d=>d.sample?<><p>Latest {d.sample} simulated events (maximum 200) · {new Date(d.start).toLocaleString()} to {new Date(d.end).toLocaleString()}</p>
 <Drift data={d}/><Network graph={d.graph}/><Geography places={d.places}/></>:<p>No events yet. Simulate a transaction to begin.</p>}</State>
 <Autoencoder/></section>;
}
