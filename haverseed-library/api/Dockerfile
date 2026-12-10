FROM python:3.12-slim
WORKDIR /app
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1
COPY pyproject.toml README.md ./
COPY src ./src
RUN pip install --no-cache-dir .
RUN useradd --create-home librarian
USER librarian
EXPOSE 8000
# MONGO_URL must be provided: the in-memory database is a development dependency and is not installed.
CMD ["uvicorn", "haverseed_library.app:create_app", "--factory", "--host", "0.0.0.0", "--port", "8000"]
