# 1. OpenTofu bootstrap and Argo CD reconciliation

Accepted. OpenTofu owns the Argo CD Helm installation. Argo manages the versioned Kubernetes stack and Golden Path releases. A separate day-zero procedure establishes k3s on the existing VPS. Compose wraps the operator tooling and runs Cloudflare Tunnel. Production release intent is reviewed as a digest change in Git. Reverting that change restores the prior workload image.
