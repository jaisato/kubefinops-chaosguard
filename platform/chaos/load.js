import http from 'k6/http';
import { Counter, Gauge } from 'k6/metrics';

const slo = new Counter('slo_requests');
const cardinalityProbe = new Gauge('cardinality_probe');
export const options = {
  scenarios: {
    inference: {
      executor: 'constant-arrival-rate',
      rate: 10,
      timeUnit: '1s',
      duration: __ENV.RUN_DURATION || '95s',
      preAllocatedVUs: 20,
      maxVUs: 25,
    },
  },
  systemTags: ['method', 'status', 'scenario'],
};

export default function () {
  const started = Date.now();
  const r = http.post('http://gateway.finops.svc:8000/v1/infer',
    '{"prompt":"gameday"}', { headers: { 'Content-Type': 'application/json' }, timeout: '650ms' });
  const outcome = r.status === 200 ? 'success' : 'error';
  slo.add(1, { outcome });
  if (__ITER < 2) cardinalityProbe.add(1, { request_id: 'test-' + __VU + '-' + __ITER });
  console.log(JSON.stringify({ at_ms: started, duration_ms: r.timings.duration, outcome }));
}
