import http from 'k6/http';
import { check, sleep } from 'k6';

export const options = {
  vus: 20,
  duration: '60s',
  thresholds: {
    http_req_failed: ['rate<0.01'],
    'http_req_duration{kind:read}': ['p(95)<300'],
    'http_req_duration{kind:write}': ['p(95)<500'],
  },
};

const BASE_URL = __ENV.API_BASE_URL || 'http://localhost:8000';
const TOKEN = __ENV.BEARER_TOKEN || '';
const GROUP_ID = __ENV.GROUP_ID || '00000000-0000-0000-0000-000000000000';

export default function () {
  const headers = {
    Authorization: `Bearer ${TOKEN}`,
    'Accept-Language': 'en',
  };

  const health = http.get(`${BASE_URL}/api/v1/health`, { tags: { kind: 'read' } });
  check(health, { 'health 200': (r) => r.status === 200 });

  if (TOKEN && GROUP_ID !== '00000000-0000-0000-0000-000000000000') {
    const dash = http.get(`${BASE_URL}/api/v1/groups/${GROUP_ID}/dashboard`, {
      headers,
      tags: { kind: 'read' },
    });
    check(dash, { 'dashboard 200': (r) => r.status === 200 });

    const search = http.get(`${BASE_URL}/api/v1/groups/${GROUP_ID}/search?q=member`, {
      headers,
      tags: { kind: 'read' },
    });
    check(search, { 'search 200': (r) => r.status === 200 });
  }

  sleep(1);
}
