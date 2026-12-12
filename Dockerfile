FROM python:3.12-slim
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1 MKL_NUM_THREADS=1
WORKDIR /srv
COPY services/api/runtime.lock /srv/
RUN pip install --no-cache-dir -r runtime.lock
COPY packages/ packages/
COPY services/api/ services/api/
COPY alembic.ini .
RUN pip install --no-cache-dir --no-deps ./packages/shared-schemas ./packages/embroidery-engine ./services/api && pip check && useradd -m -u 10001 stitch && install -d -o stitch -g stitch -m 700 /data/private
USER stitch
CMD ["uvicorn","stitchai_api.main:app","--host","0.0.0.0","--port","8000","--no-proxy-headers","--no-access-log"]
