export type TaskStatus =
  | "pending"
  | "planning"
  | "running"
  | "waiting_for_user"
  | "waiting_for_approval"
  | "approved"
  | "cancel_requested"
  | "completed"
  | "failed"
  | "cancelled";

export interface TaskState {
  task_id: string;
  status: TaskStatus;
  plan: {
    actions: Array<{
      tool_name: string;
      description: string;
      arguments: Record<string, unknown>;
    }>;
  } | null;
  results: Array<Record<string, unknown>>;
  error_message: string | null;
  pending_approval: { approval_id: string; summary: string } | null;
}

export interface TodoItem {
  todo_id: number;
  title: string;
  due_at: string | null;
  completed: number;
}

export interface TaskMatch {
  name: string;
  path: string;
  kind: "file" | "folder";
}

const API_BASE = import.meta.env.VITE_API_BASE_URL ?? "http://127.0.0.1:8000";

async function request<T>(path: string, init?: RequestInit): Promise<T> {
  const response = await fetch(`${API_BASE}${path}`, {
    ...init,
    headers: {
      "Content-Type": "application/json",
      ...init?.headers,
    },
  });

  if (!response.ok) {
    const body = await response.json().catch(() => null) as
      | { detail?: string }
      | null;
    throw new Error(body?.detail ?? `LocalPilot API returned ${response.status}.`);
  }

  return response.json() as Promise<T>;
}

export function submitTask(message: string, conversationContext = ""): Promise<TaskState> {
  return request<TaskState>("/api/tasks", {
    method: "POST",
    body: JSON.stringify({ message, conversation_context: conversationContext }),
  });
}

export async function sendChat(message: string, conversationContext = ""): Promise<string> {
  const response = await request<{ reply: string }>("/api/chat", {
    method: "POST",
    body: JSON.stringify({ message, conversation_context: conversationContext }),
  });
  return response.reply;
}

export function getTask(taskId: string): Promise<TaskState> {
  return request<TaskState>(`/api/tasks/${encodeURIComponent(taskId)}`);
}

export function cancelTask(taskId: string): Promise<TaskState> {
  return request<TaskState>(`/api/tasks/${encodeURIComponent(taskId)}`, {
    method: "DELETE",
  });
}

export function approveTask(
  taskId: string,
  approvalId: string,
  approved: boolean,
): Promise<TaskState> {
  return request<TaskState>(`/api/tasks/${encodeURIComponent(taskId)}/approval`, {
    method: "POST",
    body: JSON.stringify({ approval_id: approvalId, approved }),
  });
}

export function getTodos(): Promise<TodoItem[]> {
  return request<TodoItem[]>("/api/todos?include_completed=true");
}

export function createTodo(title: string): Promise<TodoItem> {
  return request<TodoItem>("/api/todos", { method: "POST", body: JSON.stringify({ title }) });
}

export function updateTodo(todoId: number, update: { title?: string; completed?: boolean }): Promise<TodoItem> {
  return request<TodoItem>(`/api/todos/${todoId}`, { method: "PATCH", body: JSON.stringify(update) });
}

export function deleteTodo(todoId: number): Promise<TodoItem> {
  return request<TodoItem>(`/api/todos/${todoId}`, { method: "DELETE" });
}

export function formatTask(task: TaskState): string {
  if (!task.plan?.actions.length && !task.results.length && !task.pending_approval) {
    if (!["completed", "failed", "cancelled"].includes(task.status)) {
      return "Understanding your request…";
    }
    return "I didn’t quite catch that. Could you rephrase what you’d like me to do?";
  }
  const lines: string[] = [];

  if (task.pending_approval) {
    lines.push("I found the requested item(s). Please review before I move them to the Recycle Bin.", "", task.pending_approval.summary);
  }

  for (const [index, result] of task.results.entries()) {
    const tool = String(result.tool_name ?? "tool");
    if (result.success) {
      if (["search_files", "search_directories"].includes(tool)) continue;
      lines.push("", formatResult(tool, result.data));
    } else {
      lines.push("", String(result.error_message ?? "The action failed."));
    }
  }

  const hasSearch = task.results.some((result) => ["search_files", "search_directories"].includes(String(result.tool_name)))
    && !task.results.some((result) => result.success && ["list_directory", "open_directory", "count_files"].includes(String(result.tool_name)));
  const matches = extractTaskMatches(task);
  if (hasSearch) {
    if (matches.length) {
      const matchHeading = task.pending_approval
        ? "Files identified:"
        : matches.every((match) => match.kind === "folder")
        ? "I found these folders. Reply with a number to continue with one (for example, ‘1’):"
        : matches.every((match) => match.kind === "file")
        ? "I found these files. Reply with a number to open one, or use ‘delete 1’ to request deletion:"
        : "I found these items. Reply with a number to open one:";
      lines.push("", matchHeading, ...matches.map((match, index) =>
        `${index + 1}. ${match.kind === "folder" ? "Folder" : "File"}: ${match.name} — ${match.path}`,
      ));
    } else {
      lines.push("", "No matching files or folders found.");
    }
    for (const result of task.results) {
      if (result.success && result.error_message) lines.push("", String(result.error_message));
    }
  }

  if (task.error_message && !/^\d+ of \d+ action\(s\) failed\.$/.test(task.error_message)) lines.push("", task.error_message);
  if (lines.length) return lines.join("\n");
  return task.status === "failed" ? "I couldn’t complete that request. Try adding the file name or folder you mean." : "Done.";
}

export function extractTaskMatches(task: TaskState): TaskMatch[] {
  const matches: TaskMatch[] = [];
  const hasFolderContents = task.results.some((result) => result.success && String(result.tool_name) === "list_directory");
  for (const result of task.results) {
    const tool = String(result.tool_name ?? "");
    if (!result.success || !["search_files", "search_directories", "list_directory"].includes(tool) || !Array.isArray(result.data)) continue;
    if (hasFolderContents && tool === "search_directories") continue;
    for (const value of result.data) {
      if (!value || typeof value !== "object") continue;
      const item = value as Record<string, unknown>;
      const name = String(item.name ?? item.folder_name ?? "");
      const path = String(item.path ?? "");
      if (!name || !path) continue;
      matches.push({ name, path, kind: tool === "search_directories" || item.type === "directory" ? "folder" : "file" });
    }
  }
  return matches;
}

function formatResult(tool: string, raw: unknown): string {
  const data = raw && typeof raw === "object" ? raw as Record<string, unknown> : {};
  const list = Array.isArray(raw) ? raw : null;
  const label = (value: unknown) => typeof value === "string" ? value : "";

  if (tool === "restore_from_recycle_bin") {
    const restored = Array.isArray(data.restored) ? data.restored as Array<Record<string, unknown>> : [];
    if (!restored.length) return "No eligible Recycle Bin files were restored.";
    return "Restored " + restored.length + " file" + (restored.length === 1 ? "" : "s") + ":\n" +
      restored.map((item) => "• " + label(item.name) + " — " + label(item.path)).join("\n");
  }
  if (tool === "search_directories") {
    if (!list?.length) return "No matching folders found.";
    return `Found ${list.length} folder${list.length === 1 ? "" : "s"}:\n${list.slice(0, 20).map((item) => {
      const folder = item as Record<string, unknown>;
      return `• ${label(folder.folder_name)} — ${label(folder.path)}`;
    }).join("\n")}`;
  }
  if (tool === "open_file") return `Opened “${label(data.name)}” with its default Windows app.`;
  if (tool === "create_file") return `Created “${label(data.name)}” in ${label(data.path).replace(/[\\/][^\\/]+$/, "")}.`;
  if (tool === "delete_todo") return `Deleted “${label(data.title)}” from your todo list.`;
  if (tool === "delete_all_todos") {
    const count = Number(data.deleted_count ?? 0);
    return count ? `Deleted all ${count} todo${count === 1 ? "" : "s"}.` : "There were no todos to delete.";
  }
  if (tool === "count_files") {
    const category = label(data.category) || "files";
    const count = Number(data.count ?? 0);
    const scope = Array.isArray(data.locations_scanned) && data.locations_scanned.length
      ? ` in ${data.locations_scanned.map((item) => String(item).replaceAll("_", " ")).join(", ")}`
      : " in the selected folder";
    if (category === "photos_and_videos" && data.counts && typeof data.counts === "object") {
      const counts = data.counts as Record<string, unknown>;
      const photos = Number(counts.photos ?? 0);
      const videos = Number(counts.videos ?? 0);
      return `${data.incomplete ? "At least " : "Found "}${photos} photo${photos === 1 ? "" : "s"} and ${videos} video${videos === 1 ? "" : "s"} (${count} total)${scope}.`;
    }
    const readableCategory = category.replaceAll("_", " ");
    return `${data.incomplete ? "At least " : "Found "}${count} ${readableCategory}${scope}.`;
  }
  if (tool === "open_directory") return `Opened the folder “${label(data.folder_name)}” in File Explorer.\n${label(data.path)}`;
  if (tool === "search_files") {
    if (!list?.length) return "No matching files found.";
    return `Found ${list.length} file${list.length === 1 ? "" : "s"}:\n${list.slice(0, 20).map((item) => {
      const file = item as Record<string, unknown>;
      return `• ${label(file.name)} — ${label(file.path)}`;
    }).join("\n")}`;
  }
  if (tool === "list_todos") {
    if (!list?.length) return "You have no active todos.";
    return `Your todos:\n${list.map((item) => {
      const todo = item as Record<string, unknown>;
      const due = todo.due_at ? ` (due ${label(todo.due_at)})` : "";
      return `• ${label(todo.title)}${due}`;
    }).join("\n")}`;
  }
  if (tool === "add_todo") return `Added “${label(data.title)}” to your todo list.`;
  if (tool === "complete_todo") return `Marked “${label(data.title)}” complete.`;
  if (tool === "open_settings_page") {
    const page = label(data.page);
    const pageName = page === "home" ? "Home" : page === "microphone" ? "Microphone privacy" : page.replaceAll("_", " ");
    return `Opened Windows Settings: ${pageName}.`;
  }
  if (tool === "open_clock") return "Opened Windows Clock. Set your alarm or timer there.";
  if (tool === "launch_application") {
    const count = Number(data.instances_requested ?? 1);
    return count > 1
      ? `Requested ${count} ${label(data.name) || "application"} windows. The app may reuse an existing window.`
      : `Opened ${label(data.name) || "the application"}.`;
  }
  if (tool === "close_window") {
    const count = Number(data.closed_count ?? 1);
    return count > 1
      ? `Asked ${count} matching windows to close. Any unsaved-work prompts are handled by the apps.`
      : `Asked “${label(data.title)}” to close.`;
  }
  if (tool === "delete_to_recycle_bin") return `Moved “${label(data.path).split(/[\\/]/).pop()}” to the Recycle Bin.`;
  if (tool === "create_calendar_reminder") return `Prepared a calendar reminder for “${label(data.title)}”. Import the event in your calendar app to finish.`;
  if (tool === "get_file_metadata") return `${label(data.name)}\nLocation: ${label(data.path)}\nSize: ${String(data.size_bytes ?? "unknown")} bytes\nModified: ${label(data.modified_at)}`;
  if (tool === "list_directory") {
    const entries = Array.isArray(data.entries) ? data.entries : Array.isArray(raw) ? raw : [];
    if (!entries.length) return "This folder is empty.";
    return `Folder contents:\n${entries.slice(0, 30).map((item) => {
      if (typeof item === "string") return `• ${item}`;
      const entry = item as Record<string, unknown>;
      return `• ${label(entry.name) || "Item"}${entry.type === "directory" ? " (folder)" : ""}`;
    }).join("\n")}`;
  }
  if (list) return list.length ? `Found ${list.length} result${list.length === 1 ? "" : "s"}.` : "No results found.";
  if (typeof raw === "string") return raw;
  return "Completed successfully.";
}
