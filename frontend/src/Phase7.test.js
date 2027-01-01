import {render,screen,fireEvent,waitFor} from '@testing-library/react';
import '@testing-library/jest-dom';
import App from './App';
import {request} from './services/api';
jest.mock('./services/api');

function open(role,path){
 window.history.replaceState(null,'',path);
 request.mockImplementation(async p=>{
  if(p==='/auth/refresh')return {access_token:'test',user:{id:'test',name:'Test'}};
  if(p==='/organisations')return [{id:'a',name:'Bank A',role,plan:{code:'demo'}}];
  if(p==='/customer/home')return {cards:[{id:'c',status:'active',last_four:'0042'}],spending:[],alerts:[]};
  if(p==='/settings')return {thresholds:{low:30,medium:60,high:80},customer_alerts:true,analyst_reports:true};
  if(p==='/customer/disputes')return [{transaction_id:'t',reason:'Unrecognised',status:'pending_review',currency:'INR',amount:'12'}];
  if(p==='/reports')return [];
  return {};
 });
 render(<App/>);
}
afterEach(()=>jest.clearAllMocks());

test('customer freezes a fictional card',async()=>{
 open('customer','/app/cards');
 fireEvent.click(await screen.findByRole('button',{name:/Freeze/}));
 await waitFor(()=>expect(request).toHaveBeenCalledWith('/customer/cards/c',expect.objectContaining({method:'PATCH',body:{frozen:true}})));
});
test('customer sees simulated status and no report navigation',async()=>{
 open('customer','/app/disputes');
 expect(await screen.findByText(/pending review/)).toBeInTheDocument();
 expect(screen.queryByRole('link',{name:'Reports'})).toBeNull();
});
test('customer cannot open reports directly',async()=>{
 open('customer','/app/reports');
 expect(await screen.findByText('Access denied')).toBeInTheDocument();
 expect(request.mock.calls.some(([path])=>path==='/reports')).toBe(false);
});
test('administrator saves numeric thresholds and access policy',async()=>{
 open('organisation_admin','/app/settings');
 fireEvent.click(await screen.findByLabelText(/Allow analysts/));
 fireEvent.click(screen.getByText('Save settings'));
 await waitFor(()=>expect(request).toHaveBeenCalledWith('/settings',expect.objectContaining({method:'PUT',body:{thresholds:{low:30,medium:60,high:80},customer_alerts:true,analyst_reports:false}})));
});
test('analyst can generate reports but has no settings link',async()=>{
 open('fraud_analyst','/app/reports');
 expect(await screen.findByText('Generate report')).toBeInTheDocument();
 expect(screen.queryByRole('link',{name:'Settings'})).toBeNull();
});
