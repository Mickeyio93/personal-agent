FROM python:3.12-slim
WORKDIR /app
RUN useradd --create-home agent && mkdir -p /app/data && chown agent /app/data
COPY pyproject.toml ./
COPY src ./src
RUN pip install --no-cache-dir .
USER agent
# Bewaar /app/data op een volume (Railway: volume met mount path /app/data).
ENV DB_PATH=/app/data/agent.db
CMD ["personal-agent"]
