/**
 * Universal CloudSentry AI Node.js Monitoring Agent (zero external dependencies).
 * Collects CPU, RAM, process uptime, request count, latency, and error rate,
 * and posts to POST /api/v1/nodes/{NODE_ID}/metrics with X-Node-Key.
 */

import os from 'node:os';

const BACKEND_URL = (process.env.BACKEND_URL || 'https://cloud1st.onrender.com').replace(/\/+$/, '');
const NODE_ID = process.env.NODE_ID || '';
const NODE_KEY = process.env.NODE_API_KEY || '';
const INTERVAL_MS = Number(process.env.AGENT_INTERVAL_MS || 15000);

let requestCount = 0;
let errorCount = 0;
let latencySumMs = 0;

export function cloudsentryMiddleware(req, res, next) {
  const start = performance.now();
  res.on('finish', () => {
    requestCount += 1;
    if (res.statusCode >= 500) errorCount += 1;
    latencySumMs += performance.now() - start;
  });
  next();
}

export function collectNodeMetrics() {
  const totalMem = os.totalmem();
  const freeMem = os.freemem();
  const memPercent = Number((((totalMem - freeMem) / totalMem) * 100).toFixed(2));
  const load1m = os.loadavg()[0] || 0;
  const cpuCount = Math.max(1, os.cpus().length);
  const cpuPercent = Number(Math.min(100, (load1m / cpuCount) * 100).toFixed(2));

  const avgLatency = requestCount > 0 ? Number((latencySumMs / requestCount).toFixed(2)) : null;
  const errRate = requestCount > 0 ? Number(((errorCount / requestCount) * 100).toFixed(2)) : 0;
  const countSnapshot = requestCount;

  requestCount = 0;
  errorCount = 0;
  latencySumMs = 0;

  return {
    cpu_percent: cpuPercent,
    memory_percent: memPercent,
    disk_percent: 0,
    uptime_seconds: Number(process.uptime().toFixed(2)),
    app_latency_ms: avgLatency,
    error_rate: errRate,
    request_count: countSnapshot,
    metric_availability: {
      cpu: true,
      memory: true,
      disk: false,
      network: false,
      latency: avgLatency !== null,
      error_rate: true,
    },
    source: 'nodejs_agent',
    is_simulated: false,
    recorded_at: new Date().toISOString(),
  };
}

export function startCloudSentryAgent() {
  if (!NODE_ID || !NODE_KEY) {
    console.warn('[CloudSentry] NODE_ID or NODE_API_KEY missing; agent disabled.');
    return null;
  }
  const url = `${BACKEND_URL}/api/v1/nodes/${NODE_ID}/metrics`;
  return setInterval(async () => {
    try {
      const resp = await fetch(url, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json', 'X-Node-Key': NODE_KEY },
        body: JSON.stringify(collectNodeMetrics()),
      });
      if (!resp.ok) console.error(`[CloudSentry] Ingest HTTP ${resp.status}`);
    } catch (err) {
      console.error('[CloudSentry] Ingest error:', err.message);
    }
  }, INTERVAL_MS);
}

if (import.meta.url === `file://${process.argv[1]}`) {
  startCloudSentryAgent();
}
