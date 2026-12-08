# Small official Python image (Debian slim) - includes trusted CA certificates
# Pulled from the Amazon ECR Public mirror of the official image (avoids Docker Hub rate limits in CodeBuild)
FROM public.ecr.aws/docker/library/python:3.13-slim

# Print logs immediately (Kubernetes and CloudWatch read stdout)
ENV PYTHONUNBUFFERED=1

WORKDIR /app

# Install dependencies first: this layer is cached until requirements.txt changes
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

# Then copy the application code
COPY probe.py .

# Run as a normal user, not root (security best practice)
RUN useradd --create-home netpulse
USER netpulse

CMD ["python", "probe.py"]
