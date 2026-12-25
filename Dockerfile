# Use Python 3.11 slim image
FROM python:3.11-slim

# Set working directory
WORKDIR /app

# Install system dependencies required for OpenCV
RUN apt-get update && apt-get install -y \
    libgl1 \
    libglib2.0-0 \
    libsm6 \
    libxext6 \
    libxrender1 \
    libgomp1 \
    && rm -rf /var/lib/apt/lists/*

# Copy requirements first for better caching
COPY requirements.txt .

# Install Python dependencies
RUN pip install --no-cache-dir -r requirements.txt

# Copy application code
COPY app/ ./app/

# Copy alembic configuration and migrations
COPY alembic.ini .
COPY alembic/ ./alembic/

# Expose port (Cloud Run will set PORT environment variable)
EXPOSE 8000

# Command to run the application (migrations run in FastAPI startup)
CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000"] 