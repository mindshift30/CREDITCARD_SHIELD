import {render,screen,cleanup} from '@testing-library/react';
import '@testing-library/jest-dom';
import App from './App';
import {request} from './services/api';
jest.mock('./services/api');
afterEach(()=>{cleanup();jest.clearAllMocks();window.history.replaceState(null,'','/');});
function setup(role,path='/app'){
 window.history.replaceState(null,'',path);
 const user={id:'test-user',name:'Fictional user',email:'fictional@example.invalid',is_platform_admin:role==='platform_admin'};
 request.mockImplementation(async p=>{
   if(p==='/auth/refresh')return {access_token:'test-token',user};
   if(p==='/organisations')return role==='platform_admin'?[]:[{id:'bank-a',name:'Bank A',role,plan:{code:'demo'}}];
   if(p==='/workspace'||p==='/role/analyst')return{name:'Bank A',role};
   if(p==='/role/customer')return{workspace:{name:'Bank A'},customer:{display_name:'Fictional customer'}};
   if(p.startsWith('/platform/organisations'))return[];
   throw new Error('Unexpected route '+p);
 });
 render(<App/>);
}
test('public landing links to functional pages',async()=>{
 request.mockRejectedValue(new Error('No session'));
 render(<App/>);
 expect(screen.getByRole('heading',{name:/Protect every transaction/})).toBeInTheDocument();
 expect(screen.getByRole('link',{name:'Create demo workspace'})).toHaveAttribute('href','/register');
 await screen.findByText('Fictional financial simulation only',{exact:false});
});
test('unauthenticated protected page redirects to sign in',async()=>{
 window.history.replaceState(null,'','/app/team');
 request.mockRejectedValue(new Error('No session'));
 render(<App/>);
 expect(await screen.findByRole('heading',{name:'Sign in'})).toBeInTheDocument();
});
test('customer cannot navigate to team management',async()=>{
 setup('customer','/app/team');
 expect(await screen.findByRole('heading',{name:'Access denied'})).toBeInTheDocument();
 expect(screen.queryByRole('link',{name:'Team'})).not.toBeInTheDocument();
 expect(screen.getByRole('link',{name:'Customer overview'})).toBeInTheDocument();
});
test('platform administrator has no workspace selector or team link',async()=>{
 setup('platform_admin');
 expect(await screen.findByRole('heading',{name:'Platform administration'})).toBeInTheDocument();
 expect(screen.queryByLabelText('Workspace')).not.toBeInTheDocument();
 expect(screen.queryByRole('link',{name:'Team'})).not.toBeInTheDocument();
});
test('analyst navigation is scoped and admin links absent',async()=>{
 setup('fraud_analyst');
 expect(await screen.findByRole('link',{name:'Analyst overview'})).toBeInTheDocument();
 expect(screen.queryByRole('link',{name:'Team'})).not.toBeInTheDocument();
});
test('organisation admin navigation exposes team and audit',async()=>{
 setup('organisation_admin');
 expect(await screen.findByRole('link',{name:'Team'})).toBeInTheDocument();
 expect(screen.getByRole('link',{name:'Audit history'})).toBeInTheDocument();
});
