# devops-u2-escalabilidade

Atividade pratica da Unidade 2: escalabilidade e alta disponibilidade com Kubernetes,
Horizontal Pod Autoscaler (HPA) e monitoramento com Prometheus.

## O que tem aqui

- `app/`: aplicacao de exemplo (Python/Flask) usada nos testes. Ela expoe:
  - `GET /`: mensagem simples com o nome do pod que respondeu (mostra o balanceamento entre replicas);
  - `GET /healthz`: usado pelas sondas de liveness e readiness;
  - `GET /carga?n=200000`: gera uso real de CPU por alguns segundos, usado para provocar o HPA;
  - `GET /metrics`: metricas no formato Prometheus.
- `k8s/`: manifestos do cluster.
  - `deployment.yaml`: 3 replicas, probes, limites de CPU;
  - `service.yaml`: Service (balanceador) que distribui trafego entre as replicas;
  - `hpa.yaml`: autoescalador (min 2, max 5, alvo 50% de CPU);
  - `namespace-monitoramento.yaml`: namespace isolado para observabilidade.
- `monitoring/`: Prometheus (RBAC, ConfigMap com a config de scrape, Deployment + Service).
- `evidencias/`: saidas reais de comandos (`kubectl get pods`, `kubectl describe pod`, `kubectl get hpa`
  ao longo do teste de carga etc.), usadas como registro de execucao.
- `docs/justificativas.md`: analise tecnica dos 3 passos (o documento a ser exportado em docx/pdf para a entrega).

## Como reproduzir

Pre-requisitos: Docker Desktop rodando e Minikube instalado (`brew install minikube`).

```bash
# 1. Subir o cluster local
minikube start --driver=docker --cpus=4 --memory=6144

# 2. Construir a imagem da aplicacao e carregar no cluster (sem precisar de Docker Hub)
docker build -t devops-app:v1 app/
minikube image load devops-app:v1

# 3. Passo 1: aplicar deployment + service, verificar replicas e probes
kubectl apply -f k8s/deployment.yaml
kubectl apply -f k8s/service.yaml
kubectl get pods -l app=devops-app
kubectl describe pod <nome-do-pod>

# 4. Passo 2: metrics-server, HPA e teste de carga
minikube addons enable metrics-server
kubectl apply -f k8s/hpa.yaml
kubectl get hpa devops-app-hpa --watch

# 5. Passo 3: Prometheus
kubectl apply -f k8s/namespace-monitoramento.yaml
kubectl apply -f monitoring/prometheus-rbac.yaml
kubectl apply -f monitoring/prometheus-configmap.yaml
kubectl apply -f monitoring/prometheus-deployment.yaml
kubectl port-forward svc/prometheus-operated 9090:9090 -n monitoramento
# acessar http://localhost:9090
```

Detalhes, decisoes tecnicas e resultados observados: ver `docs/justificativas.md`.
