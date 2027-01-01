import {render,screen,fireEvent,waitFor} from '@testing-library/react';
import '@testing-library/jest-dom';
import App from './App';
import {request} from './services/api';
jest.mock('./services/api');

function open(path,role='organisation_admin',code='enterprise_demo'){
 window.history.replaceState(null,'',path);
 request.mockImplementation(async(p,options)=>{
  if(p==='/auth/refresh')return {access_token:'test',user:{id:'test',name:'Test'}};
  if(p==='/organisations')return [{id:'a',name:'Bank A',role,plan:{code}}];
  if(p==='/transactions/options')return {cards:[],devices:[],merchants:[]};
  if(p==='/api-keys')return options.method==='POST'?{secret:'fictional-once'}:[];
  if(p.startsWith('/webhooks?'))return {allowed:[],hooks:[],deliveries:[]};
  if(p.startsWith('/usage?'))return {code,events:1000,api:5,month:'2026-01',members:1,
   limits:{events_per_month:1000,workspaces:1,members:2},plans:[{code:'free',name:'Free',limits:{events_per_month:1000,members:2,workspaces:1}}],invoices:[]};
  throw new Error('Unexpected route');
 });
 render(<App/>);
}
afterEach(()=>jest.clearAllMocks());

test('admin creates a scoped expiring key and dismisses the secret',async()=>{
 open('/app/developer');
 fireEvent.change(await screen.findByLabelText('Key name'),{target:{value:'Demo key'}});
 fireEvent.click(screen.getByText('Create API key'));
 expect(await screen.findByText('fictional-once')).toBeInTheDocument();
 expect(request).toHaveBeenCalledWith('/api-keys',expect.objectContaining({method:'POST',body:{days:30,scope:'ingest',name:'Demo key'}}));
 expect(screen.getByText('Create API key')).toBeDisabled();
 fireEvent.click(screen.getByText('Dismiss secret'));
 await waitFor(()=>expect(screen.queryByText('fictional-once')).toBeNull());
 expect(screen.getByText(/No deliveries here/)).toBeInTheDocument();
});
test('free plan quota and empty history are clear',async()=>{
 open('/app/usage','organisation_admin','free');
 expect(await screen.findByText(/Monthly quota reached/)).toBeInTheDocument();
 expect(screen.getByText('Current plan')).toBeDisabled();
 expect(screen.getByText(/No simulated plan changes/)).toBeInTheDocument();
 expect(screen.queryByRole('link',{name:'Reports'})).toBeNull();
});
test('professional developer view has no webhook requests',async()=>{
 open('/app/developer','organisation_admin','professional');
 expect(await screen.findByText(/Sandbox webhooks require/)).toBeInTheDocument();
 expect(request.mock.calls.some(([path])=>path.startsWith('/webhooks'))).toBe(false);
});
test.each(['customer','fraud_analyst'])('%s cannot navigate to billing or issue keys',async role=>{
 open('/app/developer',role);
 expect(await screen.findByText('Access denied')).toBeInTheDocument();
 expect(screen.queryByRole('link',{name:'Usage & plan'})).toBeNull();
 expect(request.mock.calls.some(([path])=>path==='/api-keys')).toBe(false);
});
