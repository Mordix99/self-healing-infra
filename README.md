![CI/CD Pipeline](https://github.com/Mordix99/self-healing-infra/actions/workflows/ci-cd.yml/badge.svg)
# Self-Healing Kubernetes Infrastructure

Event-driven automated remediation system running natively inside Kubernetes. The platform monitors application health with **Prometheus** and **Alertmanager**, routes firing alerts across namespaces via internal cluster DNS to a containerized **Python (Flask)** webhook, and executes **Ansible** playbooks (`kubernetes.core`) to restore degraded workloads automatically under least-privilege **RBAC**.

---

## Architecture & Remediation Flow

```text
+-------------------+       1. Scrape metrics       +-------------------+
|   web-deployment  | <---------------------------- |    Prometheus     |
|  (namespace:      |                               |  (namespace:      |
|   web-prod)       |       2. NginxReplicasLow     |   monitoring)     |
+-------------------+ ----------------------------> +-------------------+
         ^                                                    |
         | 6. Scale replicas                                  | 3. Fire alert
         |    back to 3                                       v
+-------------------+       5. Run playbook         +-------------------+
|  Kubernetes API   | <---------------------------- |  Webhook Pod      |
|  (RBAC validated) |       remediate_nginx.yml     |  Flask + Ansible  |
+-------------------+                               |  (web-prod)       |
                                                    +-------------------+
                                                              ^
                                                              | 4. POST /alert
                                                              | (ClusterIP DNS)
                                                    +-------------------+
                                                    |   Alertmanager    |
                                                    |   (monitoring)    |
                                                    +-------------------+
```

1. **Detection:** Prometheus evaluates `nginx-alert-rule.yaml` and triggers the `NginxReplicasLow` alert when available replicas of `web-deployment` drop below the desired threshold.
2. **Routing:** Alertmanager (deployed via `kube-prometheus-stack` in the `monitoring` namespace) sends a `POST /alert` payload to the internal Kubernetes Service DNS:
   `http://self-healing-webhook-service.web-prod.svc.cluster.local:5000/alert`
3. **Validation & Execution:** The Flask receiver parses the alert payload, filters out unrelated cluster noise, and triggers `remediate_nginx.yml`.
4. **In-Cluster Remediation:** Ansible authenticates to the Kubernetes API using the Pod's mounted `ServiceAccount` token (`self-healing-sa`) and scales `web-deployment` back to 3 replicas.

---

## Key Engineering Highlights

* **Zero External Dependencies (In-Cluster Native):** Runs directly inside the `web-prod` namespace without mounting host kubeconfig files or exposing ports outside the cluster.
* **Least-Privilege RBAC Security:** Bound to a dedicated `ServiceAccount` (`self-healing-sa`) with a namespace-scoped `Role` (`self-healing-role`) granting access strictly to `deployments` and `deployments/scale` (`get`, `list`, `watch`, `update`, `patch`).
* **Automated CI/CD & Security Scanning:** Every push to `main` triggers a 3-stage GitHub Actions pipeline:
  1. **Lint:** Static code and playbook validation using `ruff` and `ansible-lint`.
  2. **Build & Scan:** Container build paired with **Trivy** vulnerability scanning (blocking builds on `CRITICAL` CVEs).
  3. **Publish:** Automated image push to GitHub Container Registry (`ghcr.io/mordix99/self-healing-infra:latest`).

---

## Tech Stack

* **Orchestration & Security:** Kubernetes (Minikube), RBAC (`ServiceAccount`, `Role`, `RoleBinding`), Helm (`kube-prometheus-stack`)
* **Automation & Backend:** Python 3.11 (Flask), Ansible (`kubernetes.core` collection)
* **Observability:** Prometheus, Alertmanager
* **CI/CD & Containers:** Docker, GitHub Actions, GitHub Container Registry (GHCR), Ruff, Ansible-lint, Trivy

---

## Repository Structure

```text
.
├── .github/workflows/       # 3-stage CI/CD pipeline (lint, Trivy scan, GHCR publish)
├── app.py                   # Flask webhook receiver filtering alerts and invoking Ansible
├── remediate_nginx.yml      # Ansible playbook scaling target deployment via kubernetes.core
├── k8s-webhook.yaml         # Kubernetes manifests (ServiceAccount, Role, RoleBinding, Deployment, Service)
├── monitoring-values.yaml   # Helm values configuring Alertmanager webhook receiver
├── nginx-alert-rule.yaml    # PrometheusRule definition for NginxReplicasLow
├── Dockerfile               # Container definition with Python runtime and Ansible dependencies
└── requirments.txt          # Python dependencies
```

---

## Deployment & Verification

### 1. Deploy Webhook & RBAC (`web-prod`)
```bash
kubectl create namespace web-prod --dry-run=client -o yaml | kubectl apply -f -
kubectl apply -f k8s-webhook.yaml
```

### 2. Configure Prometheus Alert Rule & Alertmanager (`monitoring`)
```bash
kubectl apply -f nginx-alert-rule.yaml
helm upgrade monitoring prometheus-community/kube-prometheus-stack \
  -n monitoring \
  --reuse-values \
  -f monitoring-values.yaml
```

### 3. Simulate Failure & Verify Self-Healing
Scale the target deployment down to `0` replicas to trigger `NginxReplicasLow`:
```bash
kubectl scale deployment web-deployment --replicas=0 -n web-prod
```

Monitor the webhook logs and watch Kubernetes automatically restore the replicas:
```bash
kubectl logs -f -n web-prod -l app=self-healing-webhook
kubectl get deployments,pods -n web-prod
```