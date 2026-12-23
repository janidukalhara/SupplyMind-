FROM python:3.12-slim
WORKDIR /srv
ENV OMP_NUM_THREADS=2 OPENBLAS_NUM_THREADS=2 MKL_NUM_THREADS=2 PYTHONUNBUFFERED=1 PYTHONDONTWRITEBYTECODE=1
RUN apt-get update && apt-get install --no-install-recommends -y libgomp1 && rm -rf /var/lib/apt/lists/*
COPY inference.txt .
COPY ml/requirements.txt ml/
COPY week2/requirements.txt week2/
RUN pip install --no-cache-dir -r inference.txt
COPY ml/*.py ml/
COPY week2/results/selected.ubj week2/results/selection.json week2/results/
COPY week3/*.py week3/
COPY week3/reference week3/reference/
COPY models models/
USER 10001
EXPOSE 8000
CMD ["sh","-c","exec python -m uvicorn engine:app --app-dir week3 --host 0.0.0.0 --port ${PORT:-8000} --workers 1"]
