# CLARITY Convertor

CLARITY Convertor is a PDF-to-structured-data tool with a React frontend and a FastAPI backend. Users can upload PDFs, convert them into page-by-page structured output, review past conversions, and manage access via role-based authentication.

## Features
- Authenticated dashboard with persistent sessions and dark/light theme toggle
- Secure PDF upload with streaming writes and per-page text extraction
- Conversion history with per-page structured output and deletion controls
- Admin management for activating users and adjusting roles
- Ollama model discovery integration for configurable conversion models

## Quick Start with Docker
1. Install Docker and Docker Compose on your machine.
2. From the project root, build and start all services:
   ```bash
   docker-compose up -d --build
   ```
3. Access the web UI at [http://localhost:3000](http://localhost:3000) and the API at [http://localhost:8000/docs](http://localhost:8000/docs).
4. Stop the stack when finished:
   ```bash
   docker-compose down
   ```

Uploads and database data persist in the project directory. To remove them completely, delete the `backend/uploads/` folder and the named Docker volume `postgres_data`.

## Local Development (without Docker)
- **Backend**
  ```bash
  cd backend
  python -m venv .venv
  source .venv/bin/activate
  pip install -r requirements.txt
  uvicorn app.main:app --reload
  ```
- **Frontend**
  ```bash
  cd frontend
  npm install
  npm start
  ```

Update the API base URLs in the frontend as needed when running on non-default hosts.

## Documentation
- `documentation.md` &mdash; in-depth architecture and API details
- `server.md` &mdash; deployment runbook for remote servers

For contributor guidelines and troubleshooting tips, see `documentation.md`.
