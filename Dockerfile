FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    TZ=America/Bogota \
    RADAR_DATA_DIR=/app/data \
    PERFIL_PATH=/app/perfil.yaml

# tzdata: el radar espacia las rondas de noche según la hora local (Colombia)
RUN apt-get update \
    && apt-get install -y --no-install-recommends tzdata \
    && rm -rf /var/lib/apt/lists/*

WORKDIR /app
COPY requirements.txt .
RUN pip install -r requirements.txt

COPY radar/ radar/
COPY config.yaml .

# Usuario sin privilegios (uid 1000 = usuario por defecto de la VM, dueño de ./data)
RUN useradd --uid 1000 --create-home radar && mkdir -p /app/data && chown radar /app/data
USER radar

# Sano si el latido tiene menos de 20 min (se actualiza cada 30 s mientras espera)
HEALTHCHECK --interval=5m --timeout=10s --start-period=15m --retries=2 \
    CMD python -c "import os,sys,time; p=os.environ['RADAR_DATA_DIR']+'/latido.txt'; sys.exit(time.time()-float(open(p).read())>1200)"

CMD ["python", "-m", "radar.monitor"]
