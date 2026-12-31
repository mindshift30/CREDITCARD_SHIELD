const API_URL = (process.env.REACT_APP_API_URL || 'http://127.0.0.1:8000/api/v1').replace(/\/$/, '');

export async function fetchHealth(signal) {
  const response = await fetch(`${API_URL}/health`, { signal });
  if (response.status !== 200 && response.status !== 503) throw new Error('Health check failed');
  const data = await response.json();
  if (!['connected', 'unavailable'].includes(data.database)) throw new Error('Invalid health response');
  return data;
}
