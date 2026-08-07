# Escalabilidade_U2: justificativas tecnicas

Aluno: Jose Lima
Repositorio: devops-u2-escalabilidade

Todos os testes abaixo foram executados de verdade, em um cluster Kubernetes local
(Minikube, driver Docker, 4 vCPUs e 6GB de memoria reservados para o cluster). As saidas
completas de cada comando estao salvas em `evidencias/` e sao citadas aqui de forma
resumida.

## Passo 1: replicas e health checks

**Aplicacao escolhida:** um servidor Python/Flask, escrito propositalmente para esta
atividade (`app/app.py`). Ele tem quatro rotas: `/` (mostra o nome do pod que respondeu,
util para provar o balanceamento de carga), `/healthz` (usada pelas sondas), `/carga`
(gera uso real de CPU, usada no Passo 2) e `/metrics` (usada pelo Prometheus no Passo 3).
Optei por escrever a propria aplicacao, em vez de usar so o Nginx, para que as tres etapas
da atividade conversem entre si em torno do mesmo componente, em vez de tres pecas soltas.

**Replicas:** o `deployment.yaml` pede 3 replicas (`spec.replicas: 3`). O Kubernetes mantem
sempre 3 copias identicas do pod rodando; se uma cair, as outras duas continuam
respondendo enquanto uma nova e criada para repor a que faltou. Essa e a ideia central de
alta disponibilidade: nao existe um unico ponto de falha.

Testei o balanceamento de verdade, chamando o Service 20 vezes de dentro do cluster
(`evidencias/passo1-balanceamento.txt`). As 20 respostas vieram com `http_status=200` e
mostraram, ao longo das chamadas, as tres replicas diferentes respondendo (identificadas
pelo proprio nome do pod, que a aplicacao devolve na resposta): `2n2ds`, `g7897` e
`j4nxv`. Isso confirma que o Service esta de fato distribuindo as requisicoes entre as
copias, e nao sempre atendendo pela mesma.

**Probes (sondas de saude), configuradas em `deployment.yaml`:**
- `readinessProbe`: pergunta a cada 5 segundos se o pod esta pronto para receber trafego
  (`GET /healthz`). Se falhar 3 vezes seguidas, o Kubernetes retira o pod da lista de
  enderecos do Service, sem matar o container. Evita que uma requisicao real seja
  direcionada para uma copia com problema.
- `livenessProbe`: a mesma pergunta, em um intervalo maior (10 segundos). Se falhar 3
  vezes seguidas, o Kubernetes entende que o processo travou de verdade e reinicia o
  container.
- `restartPolicy: Always`: garante que, se o processo cair sozinho, o Kubernetes sempre
  tenta subir ele de novo.

**Teste de falha realizado (evidencia completa em `evidencias/passo1-teste-falha.txt`):**
alterei, via `kubectl patch`, o caminho da `readinessProbe` de `/healthz` para
`/nao-existe` (um caminho que a aplicacao nao responde) e deixei o Kubernetes recriar os
pods com essa configuracao. Resultado observado, na ordem:

1. Um pod novo (`devops-app-6dc45b9747-k7mjz`) subiu com a configuracao quebrada e ficou
   `Running` mas `0/1` (container rodando, porem "nao pronto").
2. Os eventos do pod (`kubectl describe pod`) mostraram exatamente o motivo:
   `Warning Unhealthy ... Readiness probe failed: HTTP probe failed with statuscode: 404`.
3. `kubectl get endpoints devops-app` confirmou que o pod com falha nao aparece na lista
   de enderecos do Service (so os 3 IPs dos pods antigos e saudaveis apareciam). Ou seja,
   o Kubernetes isolou o pod com problema na pratica, sem que a aplicacao ficasse fora do
   ar: os 3 pods antigos continuaram `1/1` e respondendo normalmente durante todo o teste.
4. Reaplicando o `deployment.yaml` original (path `/healthz` de volta), o rollout se
   completou (`deployment "devops-app" successfully rolled out`) e os 3 enderecos
   voltaram a aparecer no Service.

Isso demonstra o comportamento pedido pela atividade: uma falha de readiness nao derruba a
aplicacao, apenas isola o pod problematico do trafego real ate ele ficar saudavel de novo.

Bonus nao planejado: durante os testes, o Docker Desktop reiniciou sozinho (por
sobrecarga de recursos) e derrubou o cluster inteiro por alguns segundos. Ao reiniciar o
Minikube, todos os componentes (etcd, API server, CoreDNS e os 3 pods da aplicacao)
subiram de volta automaticamente, sem nenhuma intervencao manual alem de religar o
cluster. Foi uma demonstracao pratica adicional (nao planejada) do quanto o Kubernetes
reconcilia o estado desejado sozinho.

## Passo 2: autoescalabilidade com HPA

**Requests e limits de CPU:** cada pod pede (`requests.cpu`) 100m (0.1 vCPU) e tem um teto
(`limits.cpu`) de 250m. O `requests` e a base que o HPA usa para calcular percentual de
uso: um pod usando 50m de CPU equivale a 50% do que ele pediu.

**HPA configurado (`hpa.yaml`):** minimo de 2 replicas, maximo de 5, alvo de 50% de
utilizacao media de CPU. Em repouso o Kubernetes mantem poucas replicas (economia de
recursos); se a media de uso passar de 50%, ele soma mais replicas, ate o teto de 5.

**Metrics-server:** habilitado via `minikube addons enable metrics-server`. E o
componente que mede o uso real de CPU/memoria de cada pod e alimenta o HPA com esse dado.
Sem ele, `kubectl get hpa` mostra `<unknown>/50%` no lugar do percentual.

**Simulacao de carga:** usei a rota `/carga?n=300000`, que forca a aplicacao a calcular
hashes SHA-256 em loop (uso real de CPU, nao simulado), disparada em rajadas de 10
chamadas simultaneas contra o Service (para atingir todas as replicas), por cerca de 200
segundos, de dentro do proprio cluster.

**Resultado observado (evidencia completa em `evidencias/passo2-hpa-inicial.txt`,
`passo2-hpa-durante-carga.txt` e `passo2-hpa-apos-carga.txt`, amostradas a cada 10 ou 20
segundos):**

| Momento | Uso medio de CPU | Replicas |
|---|---|---|
| Em repouso, antes da carga | 1% | 3 |
| Inicio da carga (+ 40s) | 1% -> 86% | 3 |
| Carga sustentada | 86% -> 125% -> 130% | 3 -> 5 (teto atingido) |
| Logo apos o fim da carga | 130% -> 2% | 5 (ainda nao reduziu) |
| ~5 minutos depois, uso baixo sustentado | 2% | 5 -> 2 (minimo) |

A cadeia de eventos bate exatamente com o esperado: o uso de CPU disparou muito acima dos
50% de alvo, o HPA reagiu escalando ate o maximo configurado (5 replicas) em menos de 1
minuto, o trafego foi absorvido pelas novas copias, e depois que a carga parou e o uso
voltou a cair, o HPA aguardou (a "janela de estabilizacao" padrao, de alguns minutos, existe
para evitar que o numero de replicas oscile para cima e para baixo a cada pico curto) antes
de reduzir de volta ao minimo de 2 replicas.

## Passo 3: monitoramento com Prometheus

**Por que um Prometheus "simples" e nao o prometheus-operator completo:** o pacote oficial
do prometheus-operator instala dezenas de CRDs e componentes pensados para clusters de
producao. Para uma atividade didatica em um cluster local, isso adiciona complexidade sem
ensinar nada a mais sobre o conceito central (coleta de metricas). Por isso usei um
Prometheus "cru": um Deployment com a imagem oficial `prom/prometheus`, configurado via
ConfigMap (`monitoring/prometheus-configmap.yaml`), com um ServiceAccount e um ClusterRole
proprios (`monitoring/prometheus-rbac.yaml`) que dao a ele permissao de perguntar a API do
Kubernetes quais pods existem.

**Como a descoberta funciona:** o Prometheus usa `kubernetes_sd_configs` (service
discovery) com `role: pod`: a cada 15 segundos ele pergunta a API do cluster quais pods
existem, e filtra (`relabel_configs`) so os que tem a annotation
`prometheus.io/scrape: "true"`. Essa annotation foi colocada no
`template.metadata.annotations` do `deployment.yaml` da aplicacao, junto com
`prometheus.io/port: "5000"` e `prometheus.io/path: "/metrics"`, indicando onde encontrar
as metricas de cada replica.

**Validacao real (evidencia em `evidencias/passo3-prometheus-targets.txt`):** consultando
`/api/v1/targets`, os dois pods entao ativos da aplicacao apareceram descobertos e com
`health=up`:
```
job=kubernetes-pods scrapeUrl=http://10.244.0.15:5000/metrics health=up lastError=
job=kubernetes-pods scrapeUrl=http://10.244.0.13:5000/metrics health=up lastError=
job=prometheus-self scrapeUrl=http://localhost:9090/metrics health=up lastError=
```

**Metricas expostas pela aplicacao:** alem das metricas padrao do processo Python (uso de
CPU, memoria, garbage collector), a aplicacao expoe duas metricas proprias via a
biblioteca `prometheus-client`: `app_requests_total` (contador de requisicoes por rota) e
`app_request_latency_seconds` (histograma de latencia da rota `/carga`).

**Consultas validadas no Prometheus (evidencia em `evidencias/passo3-queries.txt`):**
- `up`: retornou `1` para os tres alvos (os dois pods da aplicacao e o proprio
  Prometheus), confirmando coleta ativa.
- `app_requests_total`: apos gerar trafego adicional, os contadores mostraram valores reais
  e diferentes por pod e por rota, por exemplo `endpoint=/carga pod=...2n2ds valor=229` e
  `endpoint=/carga pod=...j4nxv valor=235`. Um efeito colateral interessante: o contador do
  endpoint `/healthz` (acima de 300 em cada pod) e bem maior que o dos outros, porque ele
  soma tambem todas as chamadas feitas automaticamente pelas proprias sondas de liveness e
  readiness do Passo 1, nao so as chamadas manuais. Isso e uma boa demonstracao pratica de
  como as tres etapas da atividade se enxergam: o Prometheus consegue literalmente contar
  quantas vezes o Kubernetes checou a saude de cada pod.

## Conclusao e coerencia entre as decisoes

As tres etapas se apoiam umas nas outras. As probes do Passo 1 sao o que garante que o
Service, e depois o HPA, so contem e direcionem trafego para pods de fato saudaveis. O HPA
do Passo 2 depende diretamente do `requests.cpu` definido no mesmo `deployment.yaml` do
Passo 1. E o Prometheus do Passo 3 observa exatamente os mesmos pods, usando a mesma porta
e o mesmo endpoint que a aplicacao ja expunha desde o inicio, inclusive registrando o
trafego gerado pelas proprias sondas de saude. Nao sao tres exercicios isolados: sao tres
camadas do mesmo ciclo (resiliencia, elasticidade e observabilidade), testadas de ponta a
ponta em um cluster real, com os resultados brutos versionados em `evidencias/` para
qualquer um poder conferir.
