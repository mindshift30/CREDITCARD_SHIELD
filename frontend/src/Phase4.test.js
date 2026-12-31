import {render,screen,fireEvent,cleanup,waitFor} from '@testing-library/react';
import '@testing-library/jest-dom';
import App from './App';
import {request} from './services/api';
jest.mock('./services/api');
afterEach(()=>{cleanup();jest.clearAllMocks();window.history.replaceState(null,'','/');});
const tx={id:'tx',event_key:'sim-test',amount:'100.00',currency:'INR',risk_bucket:'critical',suggested_action:'simulated_block_urgent_review',event_time:'2026-01-01T00:00:00Z'};
function setup(role,path){
 window.history.replaceState(null,'',path);
 const user={id:'analyst',name:'Fictional analyst',email:'fictional@example.invalid',is_platform_admin:false};
 let acknowledged=false,closed=false;
 request.mockImplementation(async(p,options)=>{
  if(p==='/auth/refresh')return {access_token:'test-token',user};
  if(p==='/organisations')return [{id:'bank-a',name:'Bank A',role,plan:{code:'demo'}}];
  if(p.startsWith('/fraud-detection?'))return [{...tx,score:87,model_version:'demo-version',reason:'Review requested',label:null,case_id:null}];
  if(p==='/cases'&&options.method==='POST')return {id:'case'};
  if(p==='/cases/reviewers')return [{id:'analyst',name:'Fictional analyst'}];
  if(p==='/cases/case/status'){closed=true;return {ok:true};}
  if(p==='/cases/case')return {id:'case',transaction_id:'tx',transaction:tx,created_at:tx.event_time,severity:'critical',status:closed?'closed':'investigating',priority:'urgent',reviewer_id:'analyst',reviewer_name:'Fictional analyst',disposition:closed?'legitimate':null,disposition_reason:closed?'Reviewed evidence':null,allowed_next:closed?[]:['pending_review','closed'],evidence:{...tx,merchant:'Fictional merchant',rule_hits:[],prediction:{score:87,model_version:'demo-version',explanation:{explanation:'Review requested'}}},timeline:[]};
  if(p.startsWith('/alerts?'))return [{id:'alert',case_id:'case',transaction_id:'tx',severity:'critical',message:'Simulated critical risk transaction',created_at:tx.event_time,acknowledged_at:acknowledged?tx.event_time:null}];
  if(p==='/alerts/alert/acknowledge'){acknowledged=true;return {ok:true};}
  throw new Error('Unexpected route '+p);
 });
 render(<App/>);
}
test('fraud analyst opens case from prediction',async()=>{
 setup('fraud_analyst','/app/fraud-detection');
 expect(await screen.findByText('Unreviewed')).toBeInTheDocument();
 fireEvent.click(screen.getByRole('button',{name:'Open case'}));
 expect(await screen.findByRole('heading',{name:'Case detail'})).toBeInTheDocument();
 expect(request.mock.calls.find(([p])=>p==='/cases')[1].body).toEqual({transaction_id:'tx'});
});
test('case closure requires disposition and reason',async()=>{
 setup('fraud_analyst','/app/cases/case');
 fireEvent.change(await screen.findByLabelText('Next state'),{target:{value:'closed'}});
 const button=screen.getByRole('button',{name:'Close with disposition'});
 expect(button).toBeDisabled();
 fireEvent.change(screen.getByLabelText('Human disposition'),{target:{value:'legitimate'}});
 fireEvent.change(screen.getByLabelText('Closure reason'),{target:{value:'Reviewed evidence'}});
 expect(button).toBeEnabled();fireEvent.click(button);
 expect(await screen.findByText('Human disposition: legitimate')).toBeInTheDocument();
 expect(request.mock.calls.find(([p])=>p==='/cases/case/status')[1].body).toEqual({status:'closed',disposition:'legitimate',reason:'Reviewed evidence'});
});
test('alert acknowledgement refreshes unread status',async()=>{
 setup('organisation_admin','/app/alerts');
 fireEvent.click(await screen.findByRole('button',{name:'Acknowledge'}));
 expect(await screen.findByText('Acknowledged')).toBeInTheDocument();
 expect(screen.queryByRole('button',{name:'Acknowledge'})).not.toBeInTheDocument();
});
test('customer cannot view the case route or investigation navigation',async()=>{
 setup('customer','/app/cases/case');
 expect(await screen.findByRole('heading',{name:'Access denied'})).toBeInTheDocument();
 expect(screen.queryByRole('link',{name:'Case queue'})).not.toBeInTheDocument();
 expect(request.mock.calls.some(([p])=>p==='/cases/case')).toBe(false);
});
