
FROM python:3.12-slim

WORKDIR /app

ENV PYTHONDONTWRITEBYTECODE=1
ENV PYTHONUNBUFFERED=1

COPY central/requirements.txt ./requirements.txt

RUN pip install --no-cache-dir -r requirements.txt

COPY comun/ ./comun/
COPY central/ ./central/

RUN useradd --create-home appuser

USER appuser

EXPOSE 5000/tcp
EXPOSE 5001/tcp
EXPOSE 6000/udp

CMD ["python", "-m", "central.servidor"]
