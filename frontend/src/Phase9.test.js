import {render,screen,fireEvent,waitFor} from '@testing-library/react';
import '@testing-library/jest-dom';
import App from './App';
import {request} from './services/api';
jest.mock('./services/api');

function open(route,role='fraud_analyst'){
 window.history.replaceState(null,'','/app/'+route);
 request.mockImplementation(async p=>{
  if(p==='/auth/refresh')return {access_token:'fixture',user:{id:'u',name:'Demo'}};
  if(p==='/organisations')return [{id:'a',role,name:'Bank A',plan:{code:'enterprise_demo'}}];
  if(p==='/ai/jobs')return [];
  if(p==='/knowledge/documents')return [];
  if(p==='/autoencoder')return {metrics:null};
  if(p==='/intelligence')return {sample:0};
  if(p==='/ai/chat')return {references:[{title:'Review',chunk_id:'test',excerpt:'<b>Untrusted policy</b>'}]};
  throw Error('Unexpected route');
 });
 render(<App/>);
}
afterEach(()=>jest.clearAllMocks());

test('assistant renders retrieved text literally',async()=>{
 open('assistant');
 fireEvent.change(await screen.findByLabelText('Ask about a policy'),{target:{value:'duplicate charge'}});
 fireEvent.click(screen.getByText('Find policy evidence'));
 expect(await screen.findByText('<b>Untrusted policy</b>')).toBeInTheDocument();
 expect(document.querySelector('blockquote b')).toBeNull();
});
test('analysts cannot upload policies',async()=>{
 open('knowledge');
 expect(await screen.findByText('No policies available.')).toBeInTheDocument();
 expect(screen.queryByText('Upload for review')).toBeNull();
});
test('empty analytics do not display made-up metrics',async()=>{
 open('intelligence');
 expect(await screen.findByText(/No events yet/)).toBeInTheDocument();
 expect(await screen.findByText(/No verified local artifact/)).toBeInTheDocument();
 expect(screen.queryByText('Approve separate anomaly checks')).toBeNull();
});
test.each(['assistant','knowledge','intelligence'])('customers cannot open %s',async route=>{
 open(route,'customer');
 await waitFor(()=>expect(screen.getByText('Access denied')).toBeInTheDocument());
 expect(request.mock.calls.some(([path])=>path.startsWith('/ai/')||path.startsWith('/knowledge/')||path==='/intelligence')).toBe(false);
});
