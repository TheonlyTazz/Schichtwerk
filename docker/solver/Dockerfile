FROM python:3.12-slim
WORKDIR /service
COPY docker/solver/requirements.txt ./requirements.txt
RUN pip install --no-cache-dir --requirement requirements.txt
COPY matrix_solver.py ./matrix_solver.py
COPY docker/solver/server.py ./server.py
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1
USER 1000:1000
EXPOSE 8765
CMD ["python", "server.py"]
