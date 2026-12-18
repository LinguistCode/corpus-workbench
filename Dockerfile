# SPDX-License-Identifier: GPL-3.0-or-later
# Works on arm64 (UGREEN DH4300 Plus) and amd64.
FROM python:3.12-slim
WORKDIR /srv
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
COPY app ./app
# Fixed malloc mmap threshold: large freed numpy arrays go back to the OS instead of
# staying in the heap (glibc's adaptive threshold otherwise keeps hundreds of MB).
ENV CORPUS_DATA=/data PYTHONUNBUFFERED=1 MALLOC_MMAP_THRESHOLD_=131072
EXPOSE 8000
CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000"]
