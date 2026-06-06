const API_BASE = '/v1';

export async function chat(request) {
  const response = await fetch(`${API_BASE}/chat`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(request)
  });
  if (!response.ok) {
    const error = await response.json();
    throw new Error(error.detail || 'Failed to chat');
  }
  return response.json();
}

export async function getAnalytics() {
  const response = await fetch(`${API_BASE}/analytics/summary`);
  if (!response.ok) {
    throw new Error('Failed to fetch analytics');
  }
  return response.json();
}

export async function invalidateCache(request) {
  const response = await fetch(`${API_BASE}/cache/invalidate`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(request)
  });
  if (!response.ok) {
    const error = await response.json();
    throw new Error(error.detail || 'Failed to invalidate cache');
  }
  return response.json();
}
