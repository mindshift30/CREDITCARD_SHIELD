import { useState } from 'react';
import { Link, useNavigate } from 'react-router-dom';
import { useAuth } from '../../context/AuthContext';
import { request } from '../../services/api';

const config={
 login:{title:'Sign in',path:'/auth/login',fields:[['email','Fictional email','email'],['password','Password','password']]},
 register:{title:'Create a demo account',path:'/auth/register',fields:[['name','Display name','text'],['organisation_name','Workspace name','text'],['email','Fictional email','email'],['password','Password (12?128 characters)','password']]},
 forgot:{title:'Forgot password',path:'/auth/password/forgot',fields:[['email','Fictional email','email']]},
 reset:{title:'Reset password',path:'/auth/password/reset',fields:[['token','Reset token','password'],['password','New password (12?128 characters)','password']]},
 invite:{title:'Accept invitation',path:'/invitations/accept',fields:[['token','Invitation token','password'],['name','Display name (new accounts)','text'],['password','Password (12?128 characters)','password']]}
};
export function AuthPage({kind}){
 const cfg=config[kind],auth=useAuth(),navigate=useNavigate();
 const [values,setValues]=useState(()=>({token:new URLSearchParams(window.location.hash.substring(1)).get('token')||''}));
 const [error,setError]=useState(''), [success,setSuccess]=useState(''), [busy,setBusy]=useState(false);
 async function submit(e){e.preventDefault();setBusy(true);setError('');setSuccess('');const body={};cfg.fields.forEach(([key])=>{if(values[key]||!(kind==='invite'&&key==='name'))body[key]=values[key]||'';});
 try{if(['login','register','invite'].includes(kind)){await auth.signIn(cfg.path,body);navigate('/app',{replace:true});}
 else{const data=await request(cfg.path,{method:'POST',body});setSuccess(data.message||'Password updated. You can now sign in.');setValues({});if(kind==='reset')window.history.replaceState(null,'',window.location.pathname);}}
 catch(err){setError(err.message);}finally{setBusy(false);}}
 return <section className="form-layout"><h1>{cfg.title}</h1>{['login','register','forgot'].includes(kind)&&<p className="muted">Use fictional demo addresses, such as name@example.invalid.</p>}<form onSubmit={submit}>
 {cfg.fields.map(([key,label,type])=><label key={key}>{label}<input name={key} type={type} autoComplete={key==='password'?(kind==='login'?'current-password':'new-password'):key==='token'?'off':key==='email'?'email':'off'} required={!(kind==='invite'&&key==='name')} minLength={key==='password'&&kind!=='login'?12:undefined} maxLength={key==='password'?128:undefined} value={values[key]||''} onChange={e=>setValues(v=>({...v,[key]:e.target.value}))}/></label>)}
 {error&&<p role="alert">{error}</p>}{success&&<p role="status">{success}</p>}<button disabled={busy}>{busy?'Please wait?':cfg.title}</button></form>
 <p>{kind==='login'?<><Link to="/forgot-password">Forgot password?</Link> ? <Link to="/register">Create account</Link></>:<Link to="/login">Back to sign in</Link>}</p></section>;
}
