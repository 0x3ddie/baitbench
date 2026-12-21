FROM python:3.13-slim

ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1
WORKDIR /app
COPY baitlayer/requirements.txt ./baitlayer/
RUN python -m pip install --no-cache-dir --disable-pip-version-check -r baitlayer/requirements.txt
COPY baitlayer/*.py ./baitlayer/

USER 65532:65532
EXPOSE 8080
HEALTHCHECK --interval=20s --timeout=3s --start-period=5s \
  CMD ["python", "-c", "import socket; socket.create_connection(('127.0.0.1', 8080), timeout=2).close()"]
ENTRYPOINT ["python", "-m", "baitlayer", "--listen", "0.0.0.0"]
