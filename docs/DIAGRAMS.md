# CloudSentry AI — All-Render Architecture & Design Diagrams

## 1. System Architecture
```mermaid
flowchart LR
  Inv["Sample Inventory Service (RENDER_SERVICE)"] -->|"Embedded Telemetry + X-Node-Key"| API["CloudSentry FastAPI (RENDER_API)"]
  Ord["Sample Orders Service (RENDER_SERVICE)"] -->|"HTTP /items"| Inv
  Ord -->|"Embedded Telemetry + X-Node-Key"| API
  Bil["Sample Billing Service (RENDER_SERVICE)"] -->|"HTTP /orders"| Ord
  Bil -->|"Embedded Telemetry + X-Node-Key"| API
  API -->|"APScheduler /health Probe"| Inv
  API -->|"APScheduler /health Probe"| Ord
  API -->|"APScheduler /health Probe"| Bil
  API -->|"SQLAlchemy 2.x + MLModelArtifact"| DB[("Render PostgreSQL")]
  API -->|"POST /v1/services/{id}/restart"| RenderAPI["Render REST API"]
  API -->|"REST + wss://"| UI["React Static Site (VITE_API_URL)"]
```

## 2. Data Flow Diagram (DFD)
```mermaid
flowchart TD
  Services["Render Sample Services"] -->|"Container CPU, Mem, Latency, Error Rate"| Ingest["POST /nodes/{id}/metrics"]
  Prober["APScheduler External Prober"] -->|"GET /health (Cold-Start Aware)"| Services
  Prober -->|"source=probe"| MetricsDB[("metrics table")]
  Ingest -->|"source=container_agent"| MetricsDB
  Ingest -->|"Broadcast"| WS["wss:// WebSocket Stream"]
  MetricsDB -->|"16 Rolling Features"| ML["IsolationForest + Z-Score (DB Model)"]
  ML -->|"is_anomaly=True (not Cold Start)"| Incident["Auto-Create Incident + 4-Rule RCA"]
  Incident -->|"Propose -> Approve -> Execute"| Healing["RenderApiProvider"]
  Healing -->|"Every Transition"| AuditDB[("audit_logs table")]
```

## 3. Use Case Diagram
```mermaid
flowchart LR
  Admin(("Admin")) --> UC1["Manage Users, Roles & Allowlist"]
  Admin --> UC2["View Audit Logs"]
  Operator(("Operator")) --> UC3["Register Render Services & Probe"]
  Operator --> UC4["Run Anomaly & RCA"]
  Operator --> UC5["Approve & Execute Render Restarts"]
  Operator --> UC6["Acknowledge & Resolve Incidents"]
  Viewer(("Viewer")) --> UC7["View Dashboards & Export CSV/PDF"]
  ChaosTester(("External Chaos Runner")) --> UC8["Trigger Token-Protected /chaos/*"]
```

## 4. Self-Healing Sequence Diagram
```mermaid
sequenceDiagram
  participant S as Sample Service
  participant API as FastAPI Backend
  participant ML as DB IsolationForest
  participant OP as Operator
  participant R as Render REST API

  S->>API: POST /api/v1/nodes/{id}/metrics (X-Node-Key)
  API->>ML: Load model from PostgreSQL & score window
  ML-->>API: Anomaly detected (score < 0)
  API->>API: Create Incident + 4-rule RCA
  OP->>API: POST /recovery/propose -> /submit -> /approve
  OP->>API: POST /recovery/{id}/execute
  API->>R: POST /v1/services/{serviceId}/restart (RENDER_API_KEY)
  R-->>API: 202 Accepted
  API->>S: Poll GET /health until 200 OK
  API-->>OP: status=verified, duration_ms recorded
```

## 5. Entity-Relationship (ER) Diagram (12 Tables)
```mermaid
erDiagram
  USERS ||--o{ INCIDENTS : acknowledges_resolves
  USERS ||--o{ AUDIT_LOGS : triggers
  NODES ||--o{ METRICS : reports
  NODES ||--o{ ANOMALY_EVENTS : has
  NODES ||--o{ INCIDENTS : experiences
  NODES ||--o{ RECOVERY_ACTIONS : targets
  NODES ||--o{ OPTIMIZATION_RECOMMENDATIONS : receives
  NODES ||--o{ FAILURE_INJECTIONS : targeted_by
  METRICS ||--o{ ANOMALY_EVENTS : evaluated_in
  INCIDENTS ||--o{ INCIDENT_TIMELINE : logs
  INCIDENTS ||--o{ RECOVERY_ACTIONS : remediated_by
  ML_MODEL_ARTIFACTS ||--o{ ANOMALY_EVENTS : scores
  RENDER_SERVICE_ALLOWLIST ||--o{ RECOVERY_ACTIONS : permits
```
