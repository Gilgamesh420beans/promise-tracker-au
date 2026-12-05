FROM python:3.12-slim
WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt "psycopg[binary]>=3.1"
COPY . .
ENV PT_DATA_DIR=/data
# API: docker run -p 8000:8000 image ; scheduler: docker run image python -m ptracker.cli schedule
CMD ["uvicorn", "ptracker.api:app", "--host", "0.0.0.0", "--port", "8000"]
