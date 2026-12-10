# Image unique : l'API FastAPI sert aussi le front compilé (un seul port, un seul conteneur).

# --- Étape 1 : compilation du front ------------------------------------------------------
FROM node:22-alpine AS front
WORKDIR /front
COPY frontend/package*.json ./
RUN npm ci --no-audit --no-fund
COPY frontend/ ./
RUN npm run build

# --- Étape 2 : application ---------------------------------------------------------------
FROM python:3.12-slim
ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    MPLCONFIGDIR=/tmp/matplotlib
WORKDIR /app

COPY requirements.txt ./
RUN pip install --no-cache-dir -r requirements.txt

COPY backend/ backend/
COPY config/ config/
COPY data/opendata/ data/opendata/
COPY scripts/ scripts/
COPY --from=front /front/dist frontend/dist

RUN useradd --create-home --uid 1000 htb
USER htb

EXPOSE 8000
HEALTHCHECK --interval=30s --timeout=5s --start-period=20s \
    CMD python -c "import urllib.request; urllib.request.urlopen('http://127.0.0.1:8000/api/sante')"

CMD ["sh", "scripts/demarrer_docker.sh"]
