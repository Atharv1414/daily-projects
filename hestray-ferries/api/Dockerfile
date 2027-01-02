FROM python:3.12-slim
WORKDIR /app
COPY pyproject.toml README.md ./
COPY src ./src
RUN pip install --no-cache-dir .
ENV DATABASE_URL=sqlite:///./hestray.db
EXPOSE 8000
CMD ["sh", "-c", "hestray seed && hestray serve --host 0.0.0.0"]
