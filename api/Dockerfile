FROM python:3.12-slim AS build
WORKDIR /app
COPY model/ model/
COPY api/requirements.txt api/
RUN python -m venv /opt/venv \
    && /opt/venv/bin/pip install --no-cache-dir -r api/requirements.txt \
    && /opt/venv/bin/python model/train.py

FROM python:3.12-slim
WORKDIR /app
ENV PATH="/opt/venv/bin:$PATH" OPENBLAS_NUM_THREADS=1
COPY --from=build /opt/venv /opt/venv
COPY --from=build /app/model/model-1.0.0.joblib model/
COPY api/main.py api/main.py
USER 10001:10001
EXPOSE 8000
HEALTHCHECK CMD python -c "from urllib.request import urlopen; urlopen('http://127.0.0.1:8000/health', timeout=2).close()"
CMD ["uvicorn", "api.main:app", "--host", "0.0.0.0", "--port", "8000"]
