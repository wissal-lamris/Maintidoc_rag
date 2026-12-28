# Image de MaintiDoc : la même pour l'API, l'interface Streamlit et le bot Telegram
# (seule la commande de lancement change, voir docker-compose.yml).
FROM python:3.13-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    PIP_DISABLE_PIP_VERSION_CHECK=1 \
    HF_HOME=/app/.hf_cache

WORKDIR /app
ARG TORCH_VERSION=2.15.0

# 1. PyTorch version CPU (environ 4 fois plus léger que la version CUDA), puis les autres bibliothèques.
#    Les dépendances sont installées AVANT de copier le code : un changement de code ne les réinstalle pas.
COPY requirements.txt constraints.txt ./
RUN pip install --index-url https://download.pytorch.org/whl/cpu "torch==${TORCH_VERSION}" \
 && pip install -r requirements.txt -c constraints.txt

# 2. Le code du projet (les données, les modèles et le fichier .env restent hors de l'image : voir .dockerignore)
COPY . .

# 3. Utilisateur sans droits d'administrateur
RUN useradd --create-home --uid 1000 maintidoc && mkdir -p /app/data /app/.hf_cache \
 && chown -R maintidoc /app
USER maintidoc

EXPOSE 8000 8501
CMD ["uvicorn", "api:app", "--host", "0.0.0.0", "--port", "8000"]
