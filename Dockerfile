# Start from an official minimal Linux image that already contains Python 3.13.
# The Python version should match a version supported by the project.
FROM python:3.13-slim

# Do not create .pyc cache files inside the image.
# This keeps the image smaller and avoids unnecessary writable application files.
ENV PYTHONDONTWRITEBYTECODE=1

# Write Python logs directly to the container output instead of buffering them.
# Docker logs can then display Uvicorn and application messages immediately.
ENV PYTHONUNBUFFERED=1

# Set /app as the default working directory for subsequent instructions and the
# final container command.
WORKDIR /app

# Copy only the dependency file first. Docker caches this layer, so dependencies
# do not need to be downloaded again when only source code changes.
COPY backend/app/requirements.txt /tmp/requirements.txt

# Install the exact dependencies listed by the project without retaining pip's
# download cache. The --no-cache-dir option reduces the final image size.
RUN pip install --no-cache-dir -r /tmp/requirements.txt

# Copy backend application code into /app/backend.
# The resulting module path is /app/backend/app.
COPY backend /app/backend

# Copy the static browser UI into /app/frontend.
# main.py locates this directory relative to the backend source.
COPY frontend /app/frontend

# Document that the process listens on port 8000.
# This does not publish the port by itself; Compose supplies the host mapping.
EXPOSE 8000

# Start Uvicorn, make app.main importable through --app-dir backend, listen on
# all container interfaces, and serve the FastAPI application on port 8000.
CMD ["uvicorn", "app.main:app", "--app-dir", "backend", "--host", "0.0.0.0", "--port", "8000"]
