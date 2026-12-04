FROM python:3.13-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1

WORKDIR /app
COPY pyproject.toml ./
COPY src ./src
RUN pip install . && useradd --system --no-create-home bot && mkdir /app/data && chown bot /app/data

USER bot
CMD ["python", "-m", "dc_item_linker"]
