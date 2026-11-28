# Imagem da vitrine interativa do Maestro (servidor Python, sem dependências externas).
# Construir e rodar localmente:
#   docker build -t maestro-vitrine .
#   docker run --rm -p 8000:8000 --memory 512m --cpus 1 --pids-limit 128 --read-only --tmpfs /tmp maestro-vitrine
# Para hospedar: veja PUBLIC_DEMO.md (HTTPS no proxy, --secure-cookie, --trust-proxy só atrás de proxy confiável).
FROM python:3.12-slim
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1
WORKDIR /app
COPY pyproject.toml README.md ./
COPY src ./src
RUN pip install --no-cache-dir . && useradd --create-home --uid 10001 maestro
USER maestro
EXPOSE 8000
HEALTHCHECK --interval=30s --timeout=5s CMD python -c "import urllib.request,sys; sys.exit(0 if urllib.request.urlopen('http://127.0.0.1:8000/api/health').status==200 else 1)"
CMD ["python", "-m", "maestro", "serve", "--host", "0.0.0.0", "--port", "8000"]
