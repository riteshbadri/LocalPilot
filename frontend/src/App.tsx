import { useEffect, useRef, useState } from "react";

import Header from "./components/Header";
import StatusBar from "./components/StatusBar";
import ChatArea from "./components/ChatArea";
import ChatInput from "./components/ChatInput";
import TodoPanel from "./components/TodoPanel";

import type { Message } from "./components/MessageBubble";
import { positionWindowBottomRight } from "./services/window";
import { getCurrentWindow } from "@tauri-apps/api/window";
import { LogicalSize } from "@tauri-apps/api/dpi";
import {
  cancelTask,
  approveTask,
  formatTask,
  getTask,
  submitTask,
  sendChat,
  extractTaskMatches,
  type TaskMatch,
  type TaskStatus,
} from "./services/tasks";

import "./App.css";

function conversationalReply(message: string): string | null {
  const text = message.trim().toLocaleLowerCase().replace(/[!?.,]+$/g, "");
  if (/^(hi|hello|hey|hiya|good morning|good afternoon|good evening)( there)?$/.test(text)) {
    return "Hi! I’m doing well and ready to help. What would you like me to do?";
  }
  if (/^(how are you|how are you doing|how is it going)$/.test(text)) {
    return "I’m doing well, thanks for asking! I’m ready to help with files, apps, Windows Settings, and your todos.";
  }
  if (/^(thanks|thank you|thx|cheers)$/.test(text)) return "You’re welcome! What else can I help with?";
  if (/^(who are you|what can you do|what do you know|what can you help me with)$/.test(text)) {
    return "I’m LocalPilot. I can find and open files or folders, launch and close apps, open Windows Settings pages, and manage your LocalPilot todos and reminders.";
  }
  return null;
}

function App() {
  const [messages, setMessages] = useState<Message[]>([]);
  const [todosOpen, setTodosOpen] = useState(false);
  const lastFoundDirectory = useRef<string | null>(null);
  const lastMatches = useRef<TaskMatch[]>([]);
  const lastMatchIntent = useRef<"open" | "list" | "count" | "delete">("open");
  const lastActiveTarget = useRef<{ name: string; kind: "app" | "file" | "folder" | "settings"; path?: string } | null>(null);
  const lastCountPath = useRef<string | null>(null);
  const lastCountCategory = useRef<"photos" | "videos" | "photos_and_videos">("photos");

  const [status, setStatus] = useState<
    "ready" | "processing" | "error"
  >("ready");

  useEffect(() => {
    positionWindowBottomRight();
  }, []);

  useEffect(() => {
    void (async () => {
      try {
        await getCurrentWindow().setSize(new LogicalSize(todosOpen ? 720 : 360, 480));
        await positionWindowBottomRight();
      } catch (error) {
        console.warn("Could not resize LocalPilot window:", error);
      }
    })();
  }, [todosOpen]);

  function rememberDirectories(task: Awaited<ReturnType<typeof getTask>>) {
    const hadSearch = task.results.some((result) => ["search_files", "search_directories", "list_directory"].includes(String(result.tool_name)));
    if (hadSearch) {
      lastMatches.current = extractTaskMatches(task);
      const tools = task.plan?.actions.map((action) => action.tool_name) ?? [];
      const completedListing = task.results.some((result) => result.success && String(result.tool_name) === "list_directory");
      lastMatchIntent.current = completedListing
        ? "open"
        : tools.includes("DELETE_TO_RECYCLE_BIN") || tools.includes("delete_to_recycle_bin")
        ? "delete"
        : tools.includes("COUNT_FILES") || tools.includes("count_files")
        ? "count"
        : tools.includes("SEARCH_DIRECTORIES") && (tools.includes("LIST_DIRECTORY") || tools.includes("list_directory"))
        ? "list"
        : "open";
    }
    for (const result of task.results) {
      if (result.tool_name !== "search_directories" || !result.success || !Array.isArray(result.data)) continue;
      const matches = result.data as Array<{ folder_name?: unknown }>;
      if (matches.length === 1 && typeof matches[0].folder_name === "string") {
        lastFoundDirectory.current = matches[0].folder_name;
      }
    }
    rememberTaskContext(task);
  }

  function rememberTaskContext(task: Awaited<ReturnType<typeof getTask>>) {
    const actions = task.plan?.actions ?? [];
    for (const [index, result] of task.results.entries()) {
      if (!result.success) continue;
      const tool = String(result.tool_name ?? "");
      const data = result.data && typeof result.data === "object" ? result.data as Record<string, unknown> : {};
      const action = actions[index];
      if (tool === "launch_application") {
        const name = typeof data.name === "string" ? data.name : String(action?.arguments.application_name ?? "");
        if (name) lastActiveTarget.current = { name, kind: "app" };
      } else if (tool === "open_file" && typeof data.name === "string") {
        lastActiveTarget.current = { name: data.name, kind: "file", path: typeof data.path === "string" ? data.path : undefined };
      } else if (tool === "create_file" && typeof data.name === "string") {
        lastMatches.current = [];
        lastFoundDirectory.current = null;
        lastActiveTarget.current = { name: data.name, kind: "file", path: typeof data.path === "string" ? data.path : undefined };
      } else if (tool === "open_directory" && typeof data.folder_name === "string") {
        lastActiveTarget.current = { name: data.folder_name, kind: "folder", path: typeof data.path === "string" ? data.path : undefined };
      } else if (tool === "count_files") {
        const category = action?.arguments.category;
        if (category === "photos" || category === "videos" || category === "photos_and_videos") {
          lastCountCategory.current = category;
        }
        const boundSearch = task.results.find((candidate) =>
          candidate.tool_name === "search_directories" && candidate.success && Array.isArray(candidate.data),
        );
        const found = boundSearch?.data as Array<{ path?: unknown; folder_name?: unknown }> | undefined;
        const foundPath = found?.length === 1 && typeof found[0].path === "string" ? found[0].path : undefined;
        const path = typeof action?.arguments.path === "string"
          ? action.arguments.path
          : foundPath ?? (lastActiveTarget.current?.kind === "folder" ? lastActiveTarget.current.path : undefined);
        if (path) {
          lastCountPath.current = path;
          lastActiveTarget.current = {
            name: foundPath && found?.[0].folder_name ? String(found[0].folder_name) : lastActiveTarget.current?.name ?? "folder",
            kind: "folder",
            path,
          };
        }
      } else if (tool === "open_settings_page") {
        lastActiveTarget.current = { name: "Settings", kind: "settings" };
      } else if (tool === "delete_to_recycle_bin" && typeof data.path === "string") {
        lastActiveTarget.current = { name: data.path.split(/[\\/]/).pop() ?? data.path, kind: "file", path: data.path };
      }
    }
  }

  const [activeTasks, setActiveTasks] = useState(0);
  const activeTaskCount = useRef(0);

  async function handleSend(content: string) {
    const userId = Date.now() + Math.random();
    const assistantId = userId + 1;
    const userMessage: Message = {
      id: userId,
      role: "user",
      content,
    };
    const conversationContext = messages.slice(-10)
      .map((message) => `${message.role}: ${message.content}`)
      .join("\n")
      .slice(-4000);

    const reply = conversationalReply(content);
    if (reply) {
      setMessages((previous) => [...previous, userMessage, { id: assistantId, role: "assistant", content: reply }]);
      setStatus(activeTaskCount.current > 0 ? "processing" : "ready");
      return;
    }

    const numberedFollowUp = /^(?:(?:open|click|select|choose|delete|remove)\s+)?(?:(?:file|folder|directory|result)\s+)?(?:number\s*)?#?\d+(?:st|nd|rd|th)?(?:\s+(?:to\s+open|please))?[.!?]*$/i.test(content.trim());
    const closeOtherFollowUp = /^(?:close|cloe|clsoe)\s+(?:the\s+)?(?:other|other one|remaining one)(?:\s+(?:also|too))?[.!?]*$/i.test(content.trim());
    const countMediaFollowUp = /^(?:(?:including|and|what about)\s+)?(?:the\s+)?videos?(?:\s+too)?[.!?]*$/i.test(content.trim());
    const countCurrentFolder = /\b(how\s+(many|amny)|count|number of)\b.*\b(photos?|pictures?|images?|videos?)\b.*\b(this|current|that)\s+folder\b/i.test(content);
    const requestedMatchName = content.trim().toLocaleLowerCase().replace(/\.[a-z0-9]{1,8}$/, "").replace(/[^a-z0-9]/g, "");
    const namesPreviousMatch = lastMatches.current.some((match) => match.name.replace(/\.[^.]+$/, "").toLocaleLowerCase().replace(/[^a-z0-9]/g, "") === requestedMatchName);
    const likelyAction = numberedFollowUp || closeOtherFollowUp || countMediaFollowUp || countCurrentFolder || namesPreviousMatch || /\b(open|launch|start|close|cloe|clsoe|quit|find|search|locate|show|list|copy|print|create|creaate|creat|fiel|add|delete|remove|complete|mark|set|restore|count|how many|amny|where is|make|turn on|turn off|todo|to-do)\b/i.test(content);
    if (!likelyAction) {
      setMessages((previous) => [...previous, userMessage, { id: assistantId, role: "assistant", content: "Thinking…" }]);
      setStatus("processing");
      try {
        const response = await sendChat(content, conversationContext);
        setMessages((previous) => previous.map((message) => message.id === assistantId ? { ...message, content: response } : message));
      } catch (error) {
        setMessages((previous) => previous.map((message) => message.id === assistantId ? {
          ...message,
          content: error instanceof Error ? error.message : "Chat is temporarily unavailable.",
        } : message));
      } finally {
        setStatus(activeTaskCount.current > 0 ? "processing" : "ready");
      }
      return;
    }

    setMessages((previous) => [
      ...previous,
      userMessage,
      {
        id: assistantId,
        role: "assistant",
        content: "Submitting your task…",
      },
    ]);
    setStatus("processing");
    activeTaskCount.current += 1;
    setActiveTasks(activeTaskCount.current);
    let hadError = false;
    const isFollowUpOpen = /^(open|show|fetch)\s+(it|that|this|that folder|this folder|again|agin|it again|that again)[.!?]*$/i.test(content.trim());
    const closePronoun = /^(close|shut|quit)\s+(it|that|this|that app|that window)(?:\s+(?:bro|please|now|for me))?[.!?]*$/i.test(content.trim());
    const closeOther = /^(?:close|cloe|clsoe)\s+(?:the\s+)?(?:other|other one|remaining one)(?:\s+(?:also|too))?[.!?]*$/i.test(content.trim());
    const restorePronoun = /^(restore|recover)\s+(it|that|the file|that file)[.!?]*$/i.test(content.trim());
    const openAnother = /^(?:open|launch|start)\s+(?:another(?:\s+one)?(?:\s+(?:window|instance))?|again|agin|it again|that again)[.!?]*$/i.test(content.trim());
    const openAgainWithoutTarget = /^(?:open|launch|start)\s+(?:again|agin|it again|that again)[.!?]*$/i.test(content.trim()) && !lastActiveTarget.current;
    const closeCountFollowup = content.trim().match(/^(?:close|shut|quit)\s+(\d+|one|two|three|four|five|six|seven|eight|nine|ten)\s+(?:of\s+them|of\s+those)?[.!?]*$/i);
    const selectionText = content.trim();
    const listSelectedFolder = /^(?:list|show)\b.*\b(?:in|inside)\s+(?:folder\s+)?\d+[.!?]*$/i.test(selectionText);
    const countSelectedFolder = /^(?:how many|count)\b.*\b(?:in|inside)\s+(?:folder\s+)?\d+[.!?]*$/i.test(selectionText);
    const referencedFolderNumber = (listSelectedFolder || countSelectedFolder)
      ? Number(selectionText.match(/\b(?:in|inside)\s+(?:folder\s+)?(\d+)/i)?.[1])
      : 0;
    const referencedFolder = referencedFolderNumber > 0
      ? lastMatches.current[referencedFolderNumber - 1]
      : undefined;
    const numberedSelection = selectionText.match(/^(?:(?:open|click|select|choose|delete|remove)\s+)?(?:(?:file|folder|directory|result)\s+)?(?:number\s*)?#?(\d+)(?:st|nd|rd|th)?(?:\s+(?:to\s+open|please))?[.!?]*$/i);
    const deleteSelection = /^(delete|remove)\s+/i.test(selectionText);
    let selectedMatch = numberedSelection && !listSelectedFolder && !countSelectedFolder ? lastMatches.current[Number(numberedSelection[1]) - 1] : undefined;
    if (!selectedMatch) {
      const openName = selectionText.match(/^(?:(?:open|select|choose)\s+|(?:delete|remove)\s+(?:the\s+)?(?:file\s+)?)(.+?)[.!?]*$/i)?.[1] ?? selectionText;
      if (openName) {
        const requested = openName.toLocaleLowerCase().replace(/\.[a-z0-9]{1,8}$/, "").replace(/[^a-z0-9]/g, "").replace(/(file|folder|directory)$/, "");
        const candidates = lastMatches.current.filter((match) => {
          const stem = match.name.replace(/\.[^.]+$/, "").toLocaleLowerCase().replace(/[^a-z0-9]/g, "");
          return stem === requested;
        });
        if (candidates.length === 1) selectedMatch = candidates[0];
      }
    }
    const taskRequest = countMediaFollowUp && lastCountPath.current
      ? `how many ${/^(including|and|what about)\b/i.test(content.trim()) || lastCountCategory.current === "photos" ? "photos and videos" : "videos"} at path ${lastCountPath.current}`
      : countCurrentFolder && lastActiveTarget.current?.kind === "folder" && lastActiveTarget.current.path
      ? `how many ${/\bvideos?\b/i.test(content) ? "videos" : "photos"} at path ${lastActiveTarget.current.path}`
      : selectedMatch
      ? deleteSelection && selectedMatch.kind === "file" ? `delete file at path ${selectedMatch.path}`
      : selectedMatch.kind === "folder" && lastMatchIntent.current === "list" ? `list directory at path ${selectedMatch.path}`
      : selectedMatch.kind === "folder" && lastMatchIntent.current === "count" ? `how many photos at path ${selectedMatch.path}`
      : selectedMatch.kind === "folder" ? `open directory at path ${selectedMatch.path}` : `open file at path ${selectedMatch.path}`
      : listSelectedFolder && ((referencedFolder?.kind === "folder" && referencedFolder.path) || (lastActiveTarget.current?.kind === "folder" && lastActiveTarget.current.path))
      ? `list directory at path ${referencedFolder?.kind === "folder" ? referencedFolder.path : lastActiveTarget.current?.path}`
      : countSelectedFolder && ((referencedFolder?.kind === "folder" && referencedFolder.path) || (lastActiveTarget.current?.kind === "folder" && lastActiveTarget.current.path))
      ? `how many photos at path ${referencedFolder?.kind === "folder" ? referencedFolder.path : lastActiveTarget.current?.path}`
      : closePronoun && lastActiveTarget.current
      ? `close ${lastActiveTarget.current.name}`
      : closeOther && lastActiveTarget.current?.kind === "app"
      ? `close ${lastActiveTarget.current.name}`
      : restorePronoun && lastActiveTarget.current?.kind === "file"
      ? `restore ${lastActiveTarget.current.name} from recycle bin`
      : closeCountFollowup && lastActiveTarget.current
      ? `close ${closeCountFollowup[1]} ${lastActiveTarget.current.name} windows`
      : openAnother && lastActiveTarget.current?.kind === "app"
      ? `open ${lastActiveTarget.current.name}`
      : isFollowUpOpen && lastActiveTarget.current?.kind === "app"
      ? `open ${lastActiveTarget.current.name}`
      : isFollowUpOpen && lastActiveTarget.current?.path && lastActiveTarget.current.kind === "file"
      ? `open file at path ${lastActiveTarget.current.path}`
      : isFollowUpOpen && lastActiveTarget.current?.path && lastActiveTarget.current.kind === "folder"
      ? `open directory at path ${lastActiveTarget.current.path}`
      : isFollowUpOpen && lastFoundDirectory.current
      ? `open folder ${lastFoundDirectory.current}`
      : content;

    const updateAssistant = (
      content: string,
      taskId?: string,
      taskStatus?: TaskStatus,
      approvalId?: string,
    ) => {
      setMessages((previous) => previous.map((message) =>
        message.id === assistantId
          ? { ...message, content, taskId, taskStatus, approvalId }
          : message,
      ));
    };

    try {
      const submitted = await submitTask(taskRequest, conversationContext);
      rememberDirectories(submitted);
      updateAssistant(
        formatTask(submitted),
        submitted.task_id,
        submitted.status,
        submitted.pending_approval?.approval_id,
      );

    if (openAgainWithoutTarget) {
      updateAssistant("Which app, file, or folder would you like me to open again?");
      activeTaskCount.current = Math.max(0, activeTaskCount.current - 1);
      setActiveTasks(activeTaskCount.current);
      setStatus(activeTaskCount.current ? "processing" : "ready");
      return;
    }

      let task = submitted;
      const terminalStatuses: TaskStatus[] = [
        "waiting_for_user", "waiting_for_approval", "completed", "failed", "cancelled",
      ];
      while (!terminalStatuses.includes(task.status)) {
        await new Promise((resolve) => window.setTimeout(resolve, 700));
        task = await getTask(submitted.task_id);
        rememberDirectories(task);
        updateAssistant(
          formatTask(task),
          task.task_id,
          task.status,
          task.pending_approval?.approval_id,
        );
      }
    } catch (error) {
      hadError = true;
      updateAssistant(
        error instanceof Error ? error.message : "Could not reach LocalPilot.",
      );
    } finally {
      activeTaskCount.current = Math.max(0, activeTaskCount.current - 1);
      setActiveTasks(activeTaskCount.current);
      setStatus(
        activeTaskCount.current > 0
          ? "processing"
          : hadError ? "error" : "ready",
      );
    }
  }

  async function handleCancel(taskId: string) {
    try {
      const task = await cancelTask(taskId);
      setMessages((previous) => previous.map((message) =>
        message.taskId === taskId
          ? { ...message, content: formatTask(task), taskStatus: task.status }
          : message,
      ));
    } catch (error) {
      setMessages((previous) => previous.map((message) =>
        message.taskId === taskId
          ? {
              ...message,
              content: `${message.content}\n\n${error instanceof Error ? error.message : "Cancellation failed."}`,
            }
          : message,
      ));
    }
  }

  async function handleApproval(
    taskId: string,
    approvalId: string,
    approved: boolean,
  ) {
    try {
      if (approved) {
        activeTaskCount.current += 1;
        setActiveTasks(activeTaskCount.current);
        setStatus("processing");
      }
      let task = await approveTask(taskId, approvalId, approved);
      const update = (current: typeof task) => {
        setMessages((previous) => previous.map((message) =>
          message.taskId === taskId
            ? {
                ...message,
                content: formatTask(current),
                taskStatus: current.status,
                approvalId: current.pending_approval?.approval_id,
              }
            : message,
        ));
      };
      update(task);
      rememberTaskContext(task);

      if (approved) {
        const terminalStatuses: TaskStatus[] = [
          "waiting_for_user", "waiting_for_approval", "completed", "failed", "cancelled",
        ];
        while (!terminalStatuses.includes(task.status)) {
          await new Promise((resolve) => window.setTimeout(resolve, 700));
          task = await getTask(taskId);
          update(task);
          rememberTaskContext(task);
        }
      }
    } catch (error) {
      setMessages((previous) => previous.map((message) =>
        message.taskId === taskId
          ? {
              ...message,
              content: `${message.content}\n\n${error instanceof Error ? error.message : "Approval failed."}`,
            }
          : message,
      ));
    } finally {
      if (approved) {
        activeTaskCount.current = Math.max(0, activeTaskCount.current - 1);
        setActiveTasks(activeTaskCount.current);
        setStatus(activeTaskCount.current > 0 ? "processing" : "ready");
      }
    }
  }

  function handleClear() {
    setMessages([]);
    setStatus("ready");
  }

  return (
    <main className="app-container">
      <Header onClear={handleClear} todosOpen={todosOpen} onToggleTodos={() => setTodosOpen((open) => !open)} />

      <StatusBar status={status} activeTasks={activeTasks} />

      <div className="workspace">
        <section className="chat-column">
          <ChatArea messages={messages} onCancel={handleCancel} onApproval={handleApproval} />
          <ChatInput onSend={handleSend} />
        </section>
        {todosOpen && <TodoPanel onClose={() => setTodosOpen(false)} />}
      </div>
    </main>
  );
}

export default App;
