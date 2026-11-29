# CloudSentry AI — Architecture & Design Diagrams

## 1. System Architecture
```mermaid
flowchart LR
  Agent["Python Agent (psutil + Docker SDK + HTTP Probe)"] -->|"HTTPS + X-Node-Key"| API["FastAPI Backend"]
  SampleOrders["Orders Service"] -->|"HTTP /items"| SampleInv["Inventory Service"]
  Agent -->|"HTTP Probe"| SampleOrders
  API -->|"SQLAlchemy 2.x"| DB[("PostgreSQL / SQLite")]
  API -->|"IsolationForest + Z-Score"| ML["ML Anomaly Engine"]
  API -->|"4-Rule Engine"| RCA["RCA Engine"]
  API -->|"HTTP (restart/inspect only)"| Proxy["docker-socket-proxy"]
  Proxy -->|"ro socket"| Docker["Docker Daemon"]
  API -->|"JWT WebSocket + REST"| UI["React + TypeScript + Tailwind UI"]
```

## 2. Data Flow Diagram (DFD)
```mermaid
flowchart TD
  Host["Host & Sample Services"] -->|"Raw CPU, Mem, Disk, Net, Latency"| Agent["Telemetry Agent"]
  Agent -->|"POST /metrics/ingest"| Ingest["Ingest & Auth"]
  Ingest -->|"Store Metric"| MetricsDB[("metrics table")]
  Ingest -->|"Broadcast"| WS["WebSocket Stream"]
  MetricsDB -->|"Rolling Window Features"| ML["IsolationForest + Z-Score"]
  ML -->|"is_anomaly=True"| Incident["Auto-Create Incident + RCA"]
  Incident -->|"Propose / Approve"| Recovery["Self-Healing State Machine"]
  Recovery -->|"Audit every step"| AuditDB[("audit_logs table")]
```

## 3. Use Case Diagram
```mermaid
flowchart LR
  Admin(("Admin")) --> UC1["Manage Users & Roles"]
  Admin --> UC2["View Audit Logs"]
  Operator(("Operator")) --> UC3["Register Nodes"]
  Operator --> UC4["Trigger Anomaly & RCA"]
  Operator --> UC5["Approve & Execute Recovery"]
  Operator --> UC6["Acknowledge & Resolve Incidents"]
  Viewer(("Viewer")) --> UC7["View Dashboards & Reports (Read-Only)"]
  AgentActor(("Node Agent")) --> UC8["Ingest Telemetry (X-Node-Key)"]
```

## 4. Self-Healing Sequence Diagram
```mermaid
sequenceDiagram
  participant A as Agent
  participant API as FastAPI Backend
  participant ML as IsolationForest
  participant OP as Operator
  participant P as docker-socket-proxy

  A->>API: POST /api/v1/metrics/ingest (X-Node-Key)
  API->>ML: Analyze rolling window
  ML-->>API: Anomaly detected (score < 0)
  API->>API: Create Incident + Run 4-rule RCA
  OP->>API: POST /recovery/propose -> /submit -> /approve
  OP->>API: POST /recovery/{id}/execute
  API->>P: POST /containers/{name}/restart
  P-->>API: 204 No Content
  API->>P: GET /containers/{name}/json (health check)
  P-->>API: Running=true, Health=healthy
  API-->>OP: status=verified, duration_ms recorded
```

## 5. Entity-Relationship (ER) Diagram (10 Tables)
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
```
