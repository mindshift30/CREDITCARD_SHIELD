import { useEffect, useState } from 'react';
import { fetchHealth } from '../../services/api';

export default function Status() {
  const [attempt, setAttempt] = useState(0);
  const [state, setState] = useState({ kind: 'loading' });
  useEffect(() => {
    const controller = new AbortController();
    setState({ kind: 'loading' });
    fetchHealth(controller.signal).then(data => {
      setState({ kind: 'loaded', data });
    }).catch(error => {
      if (error.name !== 'AbortError') setState({ kind: 'error' });
    });
    return () => controller.abort();
  }, [attempt]);
  const backend = state.kind === 'loading' ? 'Checking…' : state.kind === 'loaded' ? 'Reachable' : 'Unreachable';
  const database = state.kind === 'loaded' ? (state.data.database === 'connected' ? 'Connected' : 'Unavailable') : 'Not verified';
  return <main className="shell">
    <header><span className="mark" aria-hidden="true">CS</span><strong>CardShield AI</strong><span className="mode">Simulation only</span></header>
    <section className="panel" aria-labelledby="heading">
      <p className="eyebrow">Development foundation</p><h1 id="heading">System status</h1>
      <p className="intro">Verify that the API and local PostgreSQL database are ready.</p>
      <dl aria-live="polite"><div><dt>FastAPI</dt><dd>{backend}</dd></div><div><dt>PostgreSQL</dt><dd>{database}</dd></div></dl>
      {state.kind === 'error' && <p role="alert">Unable to contact the API. Start the backend and try again.</p>}
      {state.kind === 'loaded' && state.data.database === 'unavailable' && <p role="alert">The API is running, but the database is not connected.</p>}
      <button onClick={() => setAttempt(attempt + 1)} disabled={state.kind === 'loading'}>Check again</button>
    </section>
  </main>;
}
