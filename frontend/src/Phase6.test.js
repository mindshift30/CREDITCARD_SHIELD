import {render,screen,fireEvent,cleanup,waitFor} from '@testing-library/react';
import '@testing-library/jest-dom';
import App from './App';
import {request} from './services/api';
jest.mock('./services/api');
afterEach(()=>{cleanup();jest.clearAllMocks();window.history.replaceState(null,'','/');});
const rule={id:'rule-1',name:'Large amount',version:1,enabled:true,action:'hold',conditions:[{field:'amount',operator:'gte',value:500}]};
function setup(role,path){
 window.history.replaceState(null,'',path);
 request.mockImplementation(async(p,opts)=>{
  if(p==='/auth/refresh')return {access_token:'test-token',user:{id:'user',name:'Fictional user',email:'fictional@example.invalid',is_platform_admin:false}};
  if(p==='/organisations')return [{id:'bank-a',name:'Bank A',role,plan:{code:'demo'}}];
  if(p==='/rules')return opts?.method==='POST'?rule:[rule];
  if(p==='/rules/preview')return {would_hit:true,matched:true,review_level:'hold'};
  if(p==='/rules/rule-1/versions')return [rule];
  if(p==='/rules/rule-1')return {...rule,enabled:false,version:2};
  if(p==='/models')return [{id:'a',version:'xgboost-demo',state:'approved',active:true,metrics:{}},{id:'b',version:'baseline-demo',state:'approved',active:false,metrics:{}}];
  if(p==='/models/activations')return [{id:'a1',model_id:'a',version:'xgboost-demo',activated_at:'2026-01-01T00:00:00Z'},{id:'b1',model_id:'b',version:'baseline-demo',activated_at:'2025-01-01T00:00:00Z'}];
  if(p==='/models/rollback')return {ok:true};
  throw new Error('Unexpected route '+p);
 });render(<App/>);
}
test('admin previews and saves a new rule version',async()=>{
 setup('organisation_admin','/app/rules');
 fireEvent.click(await screen.findByRole('button',{name:'Edit'}));
 fireEvent.click(screen.getByRole('button',{name:'Preview rule'}));
 expect(await screen.findByText('Matched: raise review to hold')).toBeInTheDocument();
 fireEvent.click(screen.getByLabelText('Enabled'));
 fireEvent.click(screen.getByRole('button',{name:'Save new version'}));
 await waitFor(()=>expect(request.mock.calls.some(([p,o])=>p==='/rules/rule-1'&&o.body.enabled===false&&o.body.expected_version===1)).toBe(true));
});
test('analyst can preview but cannot save rule',async()=>{
 setup('fraud_analyst','/app/rules');
 fireEvent.click(await screen.findByRole('button',{name:'Load preview'}));
 expect(screen.queryByRole('button',{name:'Save new version'})).not.toBeInTheDocument();
 fireEvent.click(screen.getByRole('button',{name:'Preview rule'}));
 expect(await screen.findByText('Matched: raise review to hold')).toBeInTheDocument();
});
test('customer cannot access custom rules',async()=>{
 setup('customer','/app/rules');
 expect(await screen.findByRole('heading',{name:'Access denied'})).toBeInTheDocument();
 expect(screen.queryByRole('link',{name:'Custom rules'})).not.toBeInTheDocument();
});
test('admin rolls back model via activation history',async()=>{
 const spy=jest.spyOn(window,'confirm').mockReturnValue(true);
 setup('organisation_admin','/app/models');
 fireEvent.click(await screen.findByRole('button',{name:'Rollback previous model'}));
 await waitFor(()=>expect(request.mock.calls.some(([p,o])=>p==='/models/rollback'&&o.body.confirm)).toBe(true));
 spy.mockRestore();
});
