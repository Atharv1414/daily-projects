FROM python:3.12-slim
WORKDIR /app
COPY pyproject.toml README.md ./
COPY src ./src
RUN pip install --no-cache-dir .
ENV DATABASE_URL=sqlite:///./brindlecombe.db
EXPOSE 8000
CMD ["python", "-c", "from brindlecombe_fibre.cli import main; main(['serve', '--host', '0.0.0.0', '--port', '8000'])"]
