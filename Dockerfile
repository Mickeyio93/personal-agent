FROM python:3.12-slim
WORKDIR /app
RUN useradd --create-home agent
COPY pyproject.toml ./
COPY src ./src
RUN pip install --no-cache-dir .
USER agent
VOLUME ["/app/data"]
CMD ["personal-agent"]
