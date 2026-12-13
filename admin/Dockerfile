FROM python:3.12-slim

WORKDIR /app

ENV PYTHONDONTWRITEBYTECODE=1
ENV PYTHONUNBUFFERED=1

COPY comun/ ./comun/
COPY admin/ ./admin/

RUN useradd --create-home appuser

USER appuser

ENTRYPOINT ["python", "-m", "admin.cliente"]