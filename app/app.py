import hashlib
import socket
import time

from flask import Flask, Response, jsonify, request
from prometheus_client import CONTENT_TYPE_LATEST, Counter, Histogram, generate_latest

app = Flask(__name__)

REQUEST_COUNT = Counter("app_requests_total", "Total de requisicoes recebidas", ["endpoint"])
REQUEST_LATENCY = Histogram("app_request_latency_seconds", "Latencia das requisicoes", ["endpoint"])


@app.route("/")
def index():
    REQUEST_COUNT.labels(endpoint="/").inc()
    return jsonify(mensagem="ola, aplicacao no ar", pod=socket.gethostname())


@app.route("/healthz")
def healthz():
    REQUEST_COUNT.labels(endpoint="/healthz").inc()
    return jsonify(status="ok", pod=socket.gethostname()), 200


@app.route("/carga")
def carga():
    n = int(request.args.get("n", 200000))
    inicio = time.time()
    texto = b"stress-test-devops-u2"
    valor = "0"
    for _ in range(n):
        valor = hashlib.sha256(texto + valor.encode()).hexdigest()
    duracao = time.time() - inicio
    REQUEST_LATENCY.labels(endpoint="/carga").observe(duracao)
    REQUEST_COUNT.labels(endpoint="/carga").inc()
    return jsonify(status="processado", duracao_segundos=duracao, pod=socket.gethostname())


@app.route("/metrics")
def metrics():
    return Response(generate_latest(), mimetype=CONTENT_TYPE_LATEST)


if __name__ == "__main__":
    app.run(host="0.0.0.0", port=5000, threaded=True)
