import { render, screen } from '@testing-library/react';
import '@testing-library/jest-dom';
import App from './pages/Public/Status';
import { fetchHealth } from './services/api';

jest.mock('./services/api');

test('displays live connected status', async () => {
  fetchHealth.mockResolvedValueOnce({ database: 'connected' });
  render(<App />);
  expect(await screen.findByText('Connected')).toBeInTheDocument();
  expect(screen.getByText('Reachable')).toBeInTheDocument();
});

test('displays database outage without inventing metrics', async () => {
  fetchHealth.mockResolvedValueOnce({ database: 'unavailable' });
  render(<App />);
  expect(await screen.findByRole('alert')).toHaveTextContent('database is not connected');
});

test('reports network failure', async () => {
  fetchHealth.mockRejectedValueOnce(new Error('Network error'));
  render(<App />);
  expect(await screen.findByRole('alert')).toHaveTextContent('Unable to contact the API');
});
