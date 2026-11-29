FROM python:3.12-slim
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 LUMEN_HOST=0.0.0.0 LUMEN_DADOS=/dados LUMEN_LOG=info
WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
COPY *.py ./
COPY static ./static
COPY habilidades ./habilidades
RUN useradd --create-home lumen && mkdir -p /dados && chown lumen /dados
USER lumen
EXPOSE 7860
HEALTHCHECK --interval=60s --timeout=5s CMD python -c "import urllib.request; urllib.request.urlopen('http://127.0.0.1:7860/api/saude', timeout=4)"
CMD ["python", "app.py"]
