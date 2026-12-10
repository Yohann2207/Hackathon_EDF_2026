# Image unique : l'API FastAPI sert aussi le front compilé (un seul port, un seul conteneur).

# --- Étape 1 : compilation du front ------------------------------------------------------
FROM node:22-alpine AS front
WORKDIR /front
COPY frontend/package*.json ./
RUN npm install --no-audit --no-fund
COPY frontend/ ./
RUN npm run build

# --- Étape 2 : application ---------------------------------------------------------------
FROM python:3.12-slim
ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    HTB_CHEMIN_BASE=/var/lib/htb/htb.sqlite \
    MPLCONFIGDIR=/tmp/matplotlib
WORKDIR /app

COPY requirements.txt ./
RUN pip install --no-cache-dir -r requirements.txt

COPY backend/ backend/
COPY config/ config/
COPY scripts/ scripts/
COPY data/demo/ data/demo/
COPY --from=front /front/dist frontend/dist

# Utilisateur sans privilèges ; seule la base (volume) est accessible en écriture.
RUN useradd --create-home --uid 1000 htb \
    && mkdir -p /var/lib/htb \
    && chown htb /var/lib/htb
USER htb

EXPOSE 8000
HEALTHCHECK --interval=30s --timeout=5s --start-period=20s \
    CMD python -c "import urllib.request; urllib.request.urlopen('http://127.0.0.1:8000/api/sante')"

# Au premier démarrage, la base de démonstration est créée ; ensuite, elle est conservée.
CMD ["sh", "-c", "python scripts/preparer_demo.py --si-absente && exec uvicorn backend.app.main:app --host 0.0.0.0 --port 8000"]
