FROM python:3.12-slim
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 DESK_MODE=demo
WORKDIR /app
COPY requirements.txt /tmp/research-desk.txt
RUN pip install --no-cache-dir -r /tmp/research-desk.txt
COPY *.py sample.json ./services/research_desk/
COPY data/ ./services/research_desk/data/
COPY ui/ ./services/research_desk/ui/
USER 65534:65534
EXPOSE 18100
CMD ["python", "-m", "uvicorn", "services.research_desk.app:app", "--host", "0.0.0.0", "--port", "18100", "--workers", "1"]
