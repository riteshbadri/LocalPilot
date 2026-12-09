# LocalPilot

For the full project blueprint/status, implementation handoff, known issues,
Git state, safety boundaries, and next-session checklist, see
[docs/SESSION_HANDOFF.md](docs/SESSION_HANDOFF.md).

LocalPilot is a personal AI desktop assistant
that accepts natural language instructions and performs
desktop operations on Windows.

## Architecture

LocalPilot consists of two independent components:

### Frontend
- Tauri
- React
- Vite
- TypeScript

### Backend
- Python
- FastAPI
- Pydantic
- LangGraph

## Project Structure

- backend/: AI orchestration and desktop automation
- frontend/: Desktop widget and native application shell

## Run the backend API

From the project root in PowerShell, start FastAPI with the existing Python
environment:

```powershell
.\.venv315\Scripts\python.exe -m uvicorn app.main:app --app-dir backend --host 127.0.0.1 --port 8000
```

The task API is available at `http://127.0.0.1:8000/api`. Submit a request with
`POST /api/tasks`, poll `GET /api/tasks/{task_id}`, and request cancellation
with `DELETE /api/tasks/{task_id}`. Task state is held in memory and is cleared
when the backend restarts.

Run the widget separately from `frontend/` with `npm install` followed by
`npm run dev`. Set `VITE_API_BASE_URL` if the backend is listening somewhere
other than `http://127.0.0.1:8000`.

## Current desktop capabilities

The backend can search files and folders, inspect file metadata, discover
installed applications, launch a uniquely matched application from its trusted
index, and list visible open windows. The File Agent and Desktop Agent enforce
separate tool capabilities. Window listing is read-only; keyboard and mouse
automation are not enabled.

