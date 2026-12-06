// k6 load test for POST /payments.
// Smoke on every pull request:  k6 run -e PROFILE=smoke load/load.js
// Full load (nightly):          k6 run -e PROFILE=load  load/load.js
import http from 'k6/http';
import { check } from 'k6';

const API = __ENV.API_URL || 'http://localhost:8000';
const PROFILE = __ENV.PROFILE || 'smoke';

const profiles = {
  smoke: { vus: 1, duration: '30s' },
  load: { vus: 50, duration: '2m' },
};

export const options = {
  ...profiles[PROFILE],
  thresholds: {
    http_req_failed: ['rate<0.01'],      // < 1% errors
    http_req_duration: [`p(95)<${__ENV.P95_MS || 300}`], // p95 limit in ms, 300 by default
  },
  summaryTrendStats: ['avg', 'med', 'p(95)', 'p(99)', 'max'],
};

// Every virtual user gets its own accounts, so users never block each other on one row.
export function setup() {
  const pairs = [];
  const n = profiles[PROFILE].vus;
  for (let i = 0; i < n; i++) {
    const seed = (balance) =>
      http.post(`${API}/test-support/accounts`, JSON.stringify({ balance }), {
        headers: { 'Content-Type': 'application/json' },
      }).json('iban');
    pairs.push({ debtor: seed('100000000.00'), creditor: seed('0.00') });
  }
  return pairs;
}

export default function (pairs) {
  const { debtor, creditor } = pairs[(__VU - 1) % pairs.length];
  const res = http.post(
    `${API}/payments`,
    JSON.stringify({ debtor_iban: debtor, creditor_iban: creditor, amount: '1.00', currency: 'EUR' }),
    { headers: { 'Content-Type': 'application/json', 'Idempotency-Key': `${__VU}-${__ITER}-${Date.now()}` } },
  );
  check(res, { 'payment accepted': (r) => r.status === 201 && r.json('status') === 'ACCEPTED' });
}
