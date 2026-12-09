# LocalPilot Project Handoff

Last updated: 2026-12-10

This document is the working handoff for a new LocalPilot development session. It records the product intent, original roadmap, repository state, implementation present, recent changes, known user-visible defects, verification notes, and recommended next work. Read this before editing the project.

## 1. Product and user intent

LocalPilot is a local-first Windows desktop assistant presented as a compact Tauri/React widget. The user should describe an outcome in ordinary language; LocalPilot should infer the action, use conversation context, tolerate common misspellings, carry out supported work itself, and present human-readable results. It should not coach the user to memorize command syntax.

The planner proposes structured actions. The Python backend validates plans and arguments, checks capability and path boundaries, applies approval gates, executes actions, and reports results. The LLM must never receive unrestricted shell or operating-system access.

Repeated user priorities:

- Understand normal requests, polite wording, small spelling/grammar errors, and references such as “it”, “again”, “including videos?”, and “open”.
- Perform supported actions instead of replying with examples of prompts to type.
- Search and open nested folders; when asked to show/list a folder, display readable bullets, not raw JSON.
- Search files promptly and return numbered choices when several matches exist.
- Use a requested destination when creating files; use a default only when no destination is supplied.
- Open one unique folder directly and present numbered choices when several plausible matches exist.
- Show task/todo results in clear, conversational text.
- Launch and gracefully close apps; support requested counts where possible.
- Keep destructive filesystem actions inside approved user folders, move to Recycle Bin, and obtain confirmation for the exact target.

## 2. Original blueprint and 15-phase status

The source blueprint was pasted at:

C:\Users\Ritesh\.codex\attachments\3281f873-9c90-48d8-8109-b83f36bcd280\Pasted text.txt

Its intended stack: Tauri 2, React 19, TypeScript/Vite, Python, FastAPI, Pydantic v2, LangChain/LangGraph, Groq (blueprint model: openai/gpt-oss-120b), Windows integrations, and eventually SQLite persistence. LocalPilot is local-first, but its current reasoning/chat model is cloud-hosted through Groq.

The blueprint's old estimate of roughly 60% overall and 80% for Phase 9 is historical and approximate, not a verified current metric.

| Phase | Blueprint goal | Current repository assessment |
|---|---|---|
| 1 | Development environment | Reported complete by user. .venv315 exists; confirm it before relying on it. |
| 2 | Architecture/project structure | Foundation present. |
| 3 | Tauri shell | Present in frontend/src-tauri. |
| 4 | React widget | Present and connected to the API. |
| 5 | Native window behavior | Present; verify live Windows behavior after changes. |
| 6 | Read-only filesystem tools | Search/list/metadata present, with expanded roots, nested search, exclusions, fuzzy matching and counts. |
| 7 | Pydantic contracts | Present in backend/app/models. |
| 8 | Groq planner | Present. Natural-language reliability remains an active issue; deterministic local planning handles frequent intents. |
| 9 | Tool execution engine | Registry, dispatcher, path security, dependencies/result binding, parallel actions, task lifecycle and failure handling are present. Final stabilization and real Windows verification remain. |
| 10 | LangGraph orchestration | Implemented in backend/app/graph/orchestration.py; robustness, persistence and production checkpointing are not complete. |
| 11 | FastAPI integration | Implemented in backend/app/main.py and backend/app/api/tasks.py. |
| 12 | Frontend/backend integration | Implemented: task submission/polling, cancellation/approval, friendly rendering, todos and chat. Verify runtime after changes. |
| 13 | App discovery/launch | Partial: trusted application discovery/launch, window listing/close, allowlisted Settings and Clock launch. Broad GUI interaction and reliable multi-window behavior remain limited. |
| 14 | Multi-agent architecture | Capability-bound File/Desktop/Productivity agents exist. This is a scaffold, not a mature autonomous multi-agent system. |
| 15 | Advanced desktop/browser/document automation | Mostly future work. No general browser automation, arbitrary GUI control, content RAG, or broad document editing should be assumed. |

## 3. Architecture and file map

### Backend

- backend/app/main.py: FastAPI app, CORS and health endpoint.
- backend/app/api/tasks.py: asynchronous in-memory tasks, cancellation/approval, chat and todo endpoints.
- backend/app/planner/planner.py: deterministic local intents, typo normalization, action splitting and LLM planning fallback.
- backend/app/planner/prompts.py: tool catalog, context and safety instructions.
- backend/app/planner/llm_factory.py and config.py: model/provider configuration. Never put secrets in docs or commits.
- backend/app/models/task.py: TaskRequest/Plan/Action/State and action-binding validation.
- backend/app/models/tool.py: tool names, input contracts, result models, folder/settings enums.
- backend/app/graph/orchestration.py: LangGraph planning, validation, agent assignment, approval, execution, cancellation and finalization.
- backend/app/agents/agents.py: capability-limited File, Desktop and Productivity agents.
- backend/app/execution/tool_registry.py: approved handler registry.
- backend/app/execution/dispatcher.py: input validation, approved path checks and dispatch.
- backend/app/execution/path_security.py: approved-root containment and path checks.
- backend/app/execution/action_chaining.py: trusted search-result binding helpers.
- backend/app/execution/executor.py: dependencies, parallel independent actions, result binding, results and failure handling.
- backend/app/execution/task_runner.py and orchestrator.py: lifecycle and public orchestration interfaces.
- backend/app/automation/file_system.py: known folders, search, listing, metadata, fuzzy matching and media counts.
- backend/app/automation/file_actions.py: open/create, Recycle Bin delete and restore.
- backend/app/automation/applications.py: trusted installed-app discovery and launch.
- backend/app/automation/windows.py: visible open-window discovery.
- backend/app/automation/windows_actions.py: graceful close, allowlisted Settings destinations and Clock launch.
- backend/app/automation/productivity.py: SQLite todos and calendar-importable reminder support.

### Frontend

- frontend/src/App.tsx: chat/context state, action classification, task polling, selection and follow-up resolution.
- frontend/src/services/tasks.ts: API calls, match extraction and human-readable result formatting.
- frontend/src/components/ChatArea.tsx, MessageBubble.tsx, ChatInput.tsx: conversation, task state and approval controls.
- frontend/src/components/TodoPanel.tsx: todo list panel and controls.
- frontend/src/components/Header.tsx, StatusBar.tsx and App.css: widget controls, status and layout.
- frontend/src-tauri/tauri.conf.json and capabilities/default.json: native shell and permissions.

### API and state

- GET /api/health
- POST /api/tasks with message and optional conversation_context
- GET /api/tasks/{task_id}; DELETE /api/tasks/{task_id} to request cancellation
- POST /api/tasks/{task_id}/approval
- POST /api/chat
- GET/POST /api/todos; PATCH/DELETE /api/todos/{todo_id}
- Task state is held in memory and is cleared when the backend restarts.
- Todos are stored in %LOCALAPPDATA%\LocalPilot\todos.sqlite3.

## 4. Capabilities represented in code

Tool contracts include:

- File and directory search; listing/opening folders; metadata lookup; media/document counts.
- Create blank TXT, Markdown, CSV, XLSX and DOCX files.
- Open a selected file; move a selected file to Recycle Bin; restore one/all eligible Recycle Bin items.
- Discover and launch installed apps; request multiple launch instances; list visible windows and gracefully request close.
- Open allowlisted Settings pages (display/about/update/security/network/Bluetooth/sound/storage/apps/privacy/microphone/etc.) and launch Windows Clock.
- Add/list/complete/update/delete todos; prepare an approval-gated calendar-importable reminder.

Safety and scope limits:

- Never permanently delete. Deletion means Recycle Bin only, after identifying the exact requested file and receiving explicit approval.
- No arbitrary shell, PowerShell or executable command generation.
- App launch is restricted to trusted discovered applications/known Windows apps.
- Window close is a graceful close request, not force termination. Unsaved-work prompts remain controlled by the target app.
- Opening Clock does not set an alarm. The user configures it in Clock.
- Opening a Settings page navigates the user; it does not change protected settings automatically.
- General browser automation, document-content search/RAG and broad keyboard/mouse automation are not implemented.

## 5. User-reported issue history

Transcripts across sessions reported:

1. Planner failures for straightforward requests (Settings, typoed file/app/folder names, intermittent planning/API failures).
2. Slow/missing file search, particularly nested Desktop/Downloads/Documents folders and names with spelling mistakes, spaces, underscores or hyphens.
3. Folder search confused with opening/listing. “Open/show/fetch folder” should open File Explorer; a path request should return a path.
4. Multiple folder matches should be numbered; a unique match should open/list/count automatically.
5. Folder contents and todos should be bullets/natural language, never JSON.
6. File creation used Documents even when a nested destination such as Private was requested. Destination-only follow-ups should retain the previous filename/type.
7. Todo phrasing issues (“create a todo named leetcode”), deletion of one/all todos and follow-up context.
8. App launch/close failures, app aliases, multiple instances/windows, and references like “close it”, “open again”, “close two of them”.
9. Mixed tasks (Chrome and Brave; apps plus a folder), word-form quantities and small spelling errors were inconsistent.
10. Chat answered with command examples instead of resolving conversational follow-ups and acting.
11. Media counts/refinements (“how amny photos are there in this folder”, “including videos?”, “videos?”) lost target/category context.
12. Frontend status text and scrolling/listing-selection context were reported as confusing or problematic.

The reports describe what users observed at the time; reproduce on the current build before assuming all remain broken. The count-follow-up transcript is at C:\Users\Ritesh\.codex\attachments\95d2cbfd-3842-4104-aa0e-2f9fcebff33e\Pasted text.txt. The latest multi-app transcript is in the conversation immediately preceding this handoff.

## 6. Accumulated implementation changes

The shared working tree has received a broad implementation across previous requests:

- Expanded filesystem search/list/count support, known roots, nested directory discovery and fuzzy matching; added exclusions and path checks.
- Added dependency/result binding for directory list/open/count and file deletion; parallel scheduling for independent actions; result order and failure handling.
- Added graph orchestration, task API, cancellation/approval, task polling, agent assignments, app/window/Settings/Clock tools, file creation/restore, todo CRUD and calendar reminders.
- Added frontend API integration, friendly result rendering, numbered file/folder selection, todo side panel, task status/approval, and conversation-context references.
- Added deterministic planner intents and prompt/tool-contract instructions for common natural-language requests.
- Removed the chat instruction that explicitly told the model to ask users to phrase actions as commands.
- Added local typo normalization for examples including amny, creaate, fiel, priavate, downlaods, tow, doanlads, downalods, downloasd and notrpad.
- Added media count planning for photos/videos together and readable per-type totals.
- Most recent planner work in backend/app/planner/planner.py:
  - A count such as “open two Chrome” no longer requires “tabs” or “windows”.
  - Grouped quantities such as “open 3 Chrome 2 Notepads” are split into separate launch actions.
  - Clear “and” / “then” phrases can combine app launches and a known folder destination such as Downloads.
  - The exact reported typo examples have been normalized.

These changes were made in the current checkout across earlier turns. Do not assume they are committed.

## 7. Git and worktree state

At handoff inspection:

- Branch main; HEAD, origin/main and origin/HEAD were aligned at e874297 (Caching pipeline started).
- An earlier report of one unique local and one unique remote commit was stale at this inspection; the branch tips were no longer diverged.
- The worktree was heavily modified and uncommitted: about 30 tracked files changed, with new API/agents/automation/graph/frontend/test files and a new root requirements.txt.
- The observed recent history included cf535d4 (Updated README), bce1e71 (Entire pipeline tested), 15084b0 (Added end to end pipeline tests), and a78e94b (implemented dependency based result binding).
- A non-fatal LF-to-CRLF warning appeared for backend/app/main.py.

Before pull/rebase/merge/push, inspect git status, git log --graph --decorate --oneline --all, and git diff. Do not reset, force-push or overwrite local changes. Review the complete worktree as one coherent pending implementation.

## 8. Verification already recorded

- Backend syntax compilation passed after recent planner changes:
  .\.venv315\Scripts\python.exe -m compileall -q backend\app
- Frontend production build passed after chat/context/media-count changes:
  from frontend/, npm run build
- The latest multi-app change touched only the backend planner; backend compileall and git diff --check passed afterward.
- git diff --check returned only a non-fatal line-ending warning.
- No real app launches, file create/delete operations, or scans of personal folders were done during those checks.
- No full pytest suite or live Windows end-to-end verification was run in the latest turn. Test files exist and have substantial uncommitted changes.

From project root, deliberate verification commands:

    .\.venv315\Scripts\python.exe -m compileall -q backend\app
    .\.venv315\Scripts\python.exe -m pytest backend\tests
    Set-Location frontend
    npm run build

Backend API command:

    .\.venv315\Scripts\python.exe -m uvicorn app.main:app --app-dir backend --host 127.0.0.1 --port 8000

Frontend dev server in a separate PowerShell, from frontend/:

    npm run dev

For the Windows desktop app, start the backend, then from frontend/ run npm run tauri -- dev. A Vite-only server is the web frontend, not the packaged desktop application.

## 9. Remaining issues and risks to verify

1. **Mixed/count app launches.** Verify planner output and real Windows behavior for:
   - open 3 chrome 2 notepad
   - open two tabs of chrome and then downloads
   - open chrome and two downloads (clarify intended semantics if ambiguous)
   - open tow chrome, open notrpad, open 2 chrome 3 notepads and downloasd
   The executor reports requested instance count, but Chrome may reuse a process/window. Do not claim tabs were created when only launch requests were issued.
2. **Natural-language routing.** Determine whether short follow-ups such as “ok”, “open”, “did not open” and “videos?” reach chat or task planning. Preserve context when possible; ask one focused question when it is genuinely ambiguous. Do not provide prompt coaching.
3. **Nested-folder file creation.** The current local create planner selects known roots; a supplied transcript showed “private folder” silently falling back to Documents. Resolve through trusted directory search/result binding, ask if multiple matches, and never accept unchecked arbitrary paths.
4. **App launch/close.** Confirm aliases, fuzzy matching, requested counts, graceful closing of multiple windows and no accidental unrelated-window matches.
5. **File search quality/performance.** Verify nested search, fuzzy rank, partial-search notices/timeouts, approved roots and exclusions. Never scan protected/system directories.
6. **Result formatting and selection.** Verify numbering consistency, folder listing output, scrollbar behavior, selected-result context and chat reset.
7. **Task state/concurrency.** Task API state is in-memory. Verify task isolation, concurrent requests and cancellation/approval races.
8. **Security/approvals.** Check path traversal/symlink containment, exact file pinning, approval before Recycle Bin movement, and restore only to eligible approved roots.
9. **Calendar/alarm claims.** Reminder flow requires review/import by a calendar app; Clock only opens for the user to configure an alarm.
10. **Packaging/configuration.** Verify Groq environment setup, startup sequencing, native permissions and Windows installer/build before release.

## 10. Recommended next-session sequence

1. Read this handoff and README.md; inspect git status, current diff and history before editing.
2. Preserve and review uncommitted work; do not pull/reset/force-push blindly.
3. Run targeted planner checks for grouped counts, typo variants, destinations and follow-up context; then run backend tests and frontend build.
4. Fix nested-folder file creation with trusted directory search/result binding; cover unique, ambiguous and missing destinations.
5. Run backend and Tauri app on Windows; verify the user's sample phrases in the real UI and record actual outcomes.
6. Fix remaining file search/list/context and app/window issues discovered in live verification.
7. Review safety boundaries and edge cases; update README and this handoff with evidence.
8. Only after reviewing the full worktree and remote graph consider commits or remote synchronization.

## 11. Operating principles

- Preserve the dirty worktree; never git reset --hard, force-push or blindly pull.
- Do not claim a Windows action succeeded based solely on a plan or “instances requested” result.
- Do not invent paths, silently substitute a requested destination, or expand approved filesystem roots.
- For ambiguous targets, show numbered choices and bind the selected result to the next action.
- Keep explicit confirmation for Recycle Bin deletion and calendar reminder creation.
- Keep chat conversational and direct: no JSON dumps and no examples instructing users which command phrase to type.
- Use deterministic, validated code for common actions; keep the LLM provider/model replaceable.
