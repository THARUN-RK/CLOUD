# AWS EC2 Hybrid Node Deployment Guide

> **STATUS: NOT VERIFIED** — This guide has not been executed against live AWS infrastructure because AWS credentials are unavailable in the development environment.

## Overview
CloudSentry AI uses the **exact same Python telemetry agent** (`agent/agent.py`) on AWS EC2 instances as on local nodes. No AWS-specific agent code is required; the node is simply registered with `environment: "aws"` and authenticates via its per-node `X-Node-Key` over HTTPS.

## Prerequisites
- An AWS EC2 instance (e.g., Ubuntu 22.04 LTS, `t3.micro` or `t3.medium`)
- Outbound HTTPS (port 443) from the EC2 instance to your CloudSentry AI backend URL
- Python 3.11+ on the EC2 instance

## Steps
1. **Register the AWS Node** in CloudSentry AI (as `admin` or `operator`):
   ```bash
   curl -X POST https://<cloudsentry-backend>/api/v1/nodes/register \
     -H "Authorization: Bearer <ACCESS_TOKEN>" \
     -H "Content-Type: application/json" \
     -d '{
       "name": "aws-ec2-app-1",
       "hostname": "ip-10-0-1-42.ec2.internal",
       "environment": "aws",
       "is_simulated": false
     }'
   ```
   Save the returned `api_key` (`csn_...`).

2. **Install the Agent on EC2**:
   ```bash
   python3 -m venv venv
   source venv/bin/activate
   pip install -r agent/requirements.txt
   ```

3. **Run the Agent**:
   ```bash
   export BACKEND_URL="https://<cloudsentry-backend>"
   export NODE_API_KEY="csn_<your-node-key>"
   export PROBE_URL="http://127.0.0.1:8102/health/deep"
   python agent/agent.py --interval 10
   ```

4. **Verify in Hybrid View**:
   - Check `GET /api/v1/optimization/hybrid-summary` or the **Infrastructure / Optimization** pages in the UI to compare `local` vs `aws` node utilization.
