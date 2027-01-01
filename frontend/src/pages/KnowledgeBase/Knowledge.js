import {useState} from 'react';
import {useAuth} from '../../context/AuthContext';
import {State,useLoad,useAction,Feedback} from '../Workspaces/WorkspacePages';

const path='/knowledge/documents';
function Preview({doc,update,busy}){
 const [state]=useLoad(path+'/'+doc.id);
 return <State state={state}>{item=><article className="info-card">
 <h2>{item.title}</h2><p>Untrusted policy text. Verify the passages before use.</p>
 <div className="policy-preview">{item.chunks.map(c=><p key={c.id}>{c.text}</p>)}</div>
 {item.state==='pending'&&item.chunks.length>0&&<button disabled={busy} onClick={()=>update('/'+item.id+'/approve?reviewed_chunk='+item.chunks[0].id,'POST')}>Approve reviewed policy</button>}
 </article>}</State>;
}

export default function Knowledge(){
 const {role,call}=useAuth(),action=useAction();
 const [state,reload]=useLoad(path);
 const [selected,setSelected]=useState(null);
 const [replace,setReplace]=useState(null);
 function update(suffix,method,body){
  action.run(async()=>{
   const result=await call(path+suffix,{method,body});
   setSelected(body?result:null);setReplace(null);await reload();
  });
 }
 function upload(e){
  e.preventDefault();
  const data=new FormData(e.target);
  update(replace?'/'+replace.id:'',replace?'PUT':'POST',data);
  e.target.reset();
 }
 return <section><h1>Knowledge base</h1><p>Only approved fictional policies are searchable. Replacing a document removes prior passages and requires new approval.</p>
 {role==='organisation_admin'&&<form className="info-card" onSubmit={upload}>
 <label>{replace?'Replace '+replace.title:'Upload fictional policy'} · UTF-8 .txt · up to 64 KiB
 <input required type="file" name="file" accept=".txt,text/plain"/></label>
 <p>Plain text only. Exclude sensitive data, embedded instructions, markup and links.</p>
 <button disabled={action.busy}>{replace?'Replace policy':'Upload for review'}</button>
 {replace&&<button type="button" className="secondary" onClick={()=>setReplace(null)}>Cancel replacement</button>}</form>}
 <Feedback action={action}/>
 <State state={state}>{rows=><article className="info-card"><h2>Workspace policies</h2>{!rows.length&&<p>No policies available.</p>}
 {rows.map(d=><div className="actions" key={d.id}><strong>{d.title}</strong> {d.state}
 <button disabled={action.busy} onClick={()=>setSelected(d)}>Read</button>
 {role==='organisation_admin'&&<><button className="secondary" disabled={action.busy} onClick={()=>setReplace(d)}>Replace</button>
 <button className="secondary" disabled={action.busy} onClick={()=>{if(window.confirm('Remove this policy and all its passages?'))update('/'+d.id,'DELETE');}}>Remove</button></>}</div>)}</article>}</State>
 {selected&&!state.loading&&<Preview key={selected.id} doc={selected} update={update} busy={action.busy}/>}</section>;
}
