import {render,screen,fireEvent,cleanup,waitFor,act} from '@testing-library/react';
import '@testing-library/jest-dom';
import App from './App';
import {request,liveSocketUrl} from './services/api';
import {mergeEvents} from './pages/Dashboard/LiveMonitor';
jest.mock('./services/api');
const realWS=window.WebSocket;
const realResizeObserver=window.ResizeObserver;
beforeAll(()=>{window.ResizeObserver=class{constructor(callback){this.callback=callback;}observe(){this.callback([{contentRect:{width:500,height:240}}]);}disconnect(){}unobserve(){}};});
afterAll(()=>{window.ResizeObserver=realResizeObserver;});
let sockets=[];
class MockSocket{
 constructor(url){this.url=url;sockets.push(this);}
 send(data){this.sent=JSON.parse(data);}
 close(){this.closed=true;}
 emit(data){this.onmessage?.({data:JSON.stringify(data)});}
}
afterEach(()=>{cleanup();jest.clearAllMocks();window.history.replaceState(null,'','/');window.WebSocket=realWS;sockets=[];});
const balance={total_transactions:2,flagged_count:1,unavailable_count:0,open_cases:1,confirmed_fraud:0,average_review_seconds:null,reviewed_case_count:0,amounts:[{currency:'INR',value:'200.00',flagged_value:'100.00'}]};
const tx=(id,sequence)=>({id,sequence,event_key:'sim-'+id,event_time:'2026-01-01T00:00:00Z',merchant:'Fictional grocery',currency:'INR',amount:'100.00',risk_bucket:'critical',suggested_action:'simulated_block_urgent_review'});
function setup(role,path){
 window.history.replaceState(null,'',path);
 const user={id:'user',name:'Fictional analyst',email:'fictional@example.invalid',is_platform_admin:false};
 request.mockImplementation(async p=>{
  if(p==='/auth/refresh')return {access_token:'test-token',user};
  if(p==='/organisations')return [{id:'bank-a',name:'Bank A',role,plan:{code:'demo'}}];
  if(p.startsWith('/dashboard?'))return {metrics:balance,risks:[{risk:'high',count:1}],trend:[],merchants:[{id:'merchant',name:'Fictional grocery'}]};
  if(p.startsWith('/transactions?'))return [];
  if(p==='/live/authorize')return {ticket:'test-ticket'};
  throw new Error('Unexpected route '+p);
 });
 liveSocketUrl.mockReturnValue('ws://localhost:8000/api/v1/live/ws');
 render(<App/>);
}
test('dashboard filter and metric drilldown preserve scope',async()=>{
 setup('fraud_analyst','/app');
 expect(await screen.findByText('Organisation dashboard',{selector:'h1'})).toBeInTheDocument();
 await screen.findByText('Flagged transactions');
 await screen.findByText('Fictional grocery',{selector:'option'});
 fireEvent.change(screen.getByLabelText('Merchant'),{target:{value:'merchant'}});
 await waitFor(()=>expect(request.mock.calls.some(([p])=>p.includes('/dashboard?merchant_id=merchant'))).toBe(true));
 const heading=await screen.findByText('Flagged transactions');
 const flagged=heading.parentElement.querySelector('a');
 expect(flagged).toHaveAttribute('href','/app/transactions?merchant_id=merchant&flagged=true');
 fireEvent.click(flagged);
 expect(await screen.findByText('Transactions',{selector:'h1'})).toBeInTheDocument();
 await waitFor(()=>expect(request.mock.calls.some(([p])=>p.includes('/transactions?merchant_id=merchant&flagged=true'))).toBe(true));
});
test('live pause and reconnect retain cursor and deduplicate replay',async()=>{
 window.WebSocket=MockSocket;setup('fraud_analyst','/app/live');
 await waitFor(()=>expect(sockets.length).toBe(1));
 act(()=>sockets[0].onopen());expect(sockets[0].sent.after).toBeNull();
 act(()=>sockets[0].emit({type:'events',cursor:'1',events:[tx('one','1')]}));
 expect(await screen.findByText('sim-one')).toBeInTheDocument();
 fireEvent.click(screen.getByRole('button',{name:'Pause'}));expect(sockets[0].closed).toBe(true);
 expect(screen.getByRole('status')).toHaveTextContent('Paused');
 fireEvent.click(screen.getByRole('button',{name:'Resume'}));await waitFor(()=>expect(sockets.length).toBe(2));
 act(()=>sockets[1].onopen());expect(sockets[1].sent.after).toBe('1');
 act(()=>sockets[1].emit({type:'events',cursor:'2',events:[tx('one','1'),tx('two','2')]}));
 expect(await screen.findByText('sim-two')).toBeInTheDocument();
 expect(screen.getAllByText('sim-one')).toHaveLength(1);
 fireEvent.click(screen.getByRole('button',{name:'Reconnect'}));await waitFor(()=>expect(sockets.length).toBe(3));
 act(()=>sockets[2].onopen());expect(sockets[2].sent.after).toBe('2');
});
test('customer cannot open live monitor',async()=>{
 setup('customer','/app/live');
 expect(await screen.findByRole('heading',{name:'Access denied'})).toBeInTheDocument();
 expect(request.mock.calls.some(([p])=>p==='/live/authorize')).toBe(false);
});
test('dedupe preserves sequence order at large cursor values',()=>{
 expect(mergeEvents([tx('first','9007199254740992')],[tx('first','9007199254740992'),tx('second','9007199254740993')]).map(x=>x.id)).toEqual(['second','first']);
});
