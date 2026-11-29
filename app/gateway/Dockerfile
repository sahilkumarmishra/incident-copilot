# Recipe for building the gateway's container

# Start from a small official Python image (works on Apple Silicon)
FROM python:3.11-slim

# Work inside /app in the container
WORKDIR /app

# Install the libraries first (Docker caches this step, so rebuilds are fast)
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

# Copy our code in
COPY main.py .

# Start the web server on port 8000
CMD ["uvicorn", "main:app", "--host", "0.0.0.0", "--port", "8000", "--no-access-log"]
