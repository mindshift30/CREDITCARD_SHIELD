import {render,screen,fireEvent,cleanup,waitFor} from '@testing-library/react';
import '@testing-library/jest-dom';
import App from './App';
import {request} from './services/api';
jest.mock('./services/api');
afterEach(()=>{cleanup();jest.clearAllMocks();window.history.replaceState(null,'','/');});
function setup(role,path){
 window.history.replaceState(null,'',path);
 const user={id:'test-user',name:'Fictional user',email:'fictional@example.invalid',is_platform_admin:false};
 request.mockImplementation(async (p,options)=>{
   if(p==='/auth/refresh')return {access_token:'test-token',user};
   if(p==='/organisations')return [{id:'bank-a',name:'Bank A',role,plan:{code:'demo'}}];
   if(p==='/transactions/options')return {cards:[{id:'card',last_four:'0001',token:'synthetic-card'}],merchants:[{id:'merchant',name:'fictional-grocery'}],devices:[{id:'device',name:'fictional-mobile'}]};
   if(p==='/transactions/simulate')return {created:1,transactions:[{id:'tx',amount:'100.00',currency:'INR',risk_bucket:'unavailable',suggested_action:'simulated_review'}]};
   if(p.startsWith('/transactions?'))return [];
   if(p==='/transactions/import/preview')return {columns:['event_key','amount'],valid_rows:1,duplicate_rows:[3],errors:[]};
   if(p==='/transactions/import')return {created:1,duplicate_rows:[3],errors:[]};
   throw new Error('Unexpected route '+p);
 });
 render(<App/>);
}
test('admin simulator submits fictional event and shows review outcome',async()=>{
 setup('organisation_admin','/app/simulator');
 const button=await screen.findByRole('button',{name:'Generate simulated transactions'});
 await waitFor(()=>expect(button).toBeEnabled());
 const external=screen.getByRole('checkbox',{name:/Use external API/});
 expect(external).not.toBeChecked();
 fireEvent.click(external);
 fireEvent.click(button);
 expect(await screen.findByText('1 simulated events saved')).toBeInTheDocument();
 expect(screen.getByText('unavailable')).toBeInTheDocument();
 expect(request.mock.calls.find(([p])=>p==='/transactions/simulate')[1].body.external.customer_age).toBe(35);
});
test('customer cannot open simulator or model registry',async()=>{
 setup('customer','/app/simulator');
 expect(await screen.findByRole('heading',{name:'Access denied'})).toBeInTheDocument();
 expect(screen.queryByRole('link',{name:'Simulator'})).not.toBeInTheDocument();
 expect(screen.getByRole('link',{name:'My transactions'})).toBeInTheDocument();
});
test('CSV preview shows duplicate count and enables import',async()=>{
 setup('fraud_analyst','/app/import');
 const file=await screen.findByLabelText('CSV file');
 fireEvent.change(file,{target:{files:[new File(['event_key,amount\nsim-A,100'],'fictional.csv',{type:'text/csv'})]}});
 fireEvent.click(screen.getByRole('button',{name:'Preview and validate'}));
 expect(await screen.findByText('1 valid rows · 1 duplicates · 0 invalid')).toBeInTheDocument();
 fireEvent.click(screen.getByRole('button',{name:'Import valid rows'}));
 expect(await screen.findByRole('heading',{name:'Import complete'})).toBeInTheDocument();
});
