// Lab 5: load test. Watch the dashboard and `kubectl get hpa -n churn -w` while it runs.
//   k6 run -e URL=http://localhost:8080 loadtest/k6.js
import http from "k6/http";
import { check, sleep } from "k6";

export const options = {
  stages: [
    { duration: "30s", target: 20 },
    { duration: "2m", target: 60 },
    { duration: "30s", target: 0 },
  ],
  thresholds: {
    http_req_failed: ["rate<0.01"],        // the SLO: 99% succeed
    http_req_duration: ["p(95)<300"],      // the SLO: p95 under 300 ms
  },
};

const contracts = ["month-to-month", "one-year", "two-year"];
const services = ["dsl", "fiber", "none"];

export default function () {
  const body = JSON.stringify({
    tenure_months: Math.floor(Math.random() * 72),
    monthly_charges: 20 + Math.random() * 100,
    contract: contracts[Math.floor(Math.random() * 3)],
    internet_service: services[Math.floor(Math.random() * 3)],
    support_calls: Math.floor(Math.random() * 6),
  });
  const res = http.post(`${__ENV.URL}/predict`, body, { headers: { "Content-Type": "application/json" } });
  check(res, { "status is 200": (r) => r.status === 200 });
  sleep(0.1);
}
