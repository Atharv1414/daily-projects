FROM python:3.12-slim
WORKDIR /app
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1
COPY pyproject.toml README.md ./
COPY src ./src
RUN pip install --no-cache-dir . uvicorn
RUN useradd --create-home pantry
USER pantry
EXPOSE 8000
# MONGO_URL and WFB_VOLUNTEER_TOKENS and WFB_COORDINATOR_TOKENS must be provided; without MONGO_URL the app would need
# the mongomock dev dependency, which this image deliberately does not install.
CMD ["uvicorn", "wendlecombe_food_bank.app:create_app", "--factory", "--host", "0.0.0.0", "--port", "8000"]
