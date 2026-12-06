import {  useEffect, useState } from "react";

import Header from "./components/Header";
import StatusBar from "./components/StatusBar";
import ChatArea from "./components/ChatArea";
import ChatInput from "./components/ChatInput";

import type { Message } from "./components/MessageBubble";
import { positionWindowBottomRight } from "./services/window";

import "./App.css";

function App() {
  const [messages, setMessages] = useState<Message[]>([]);

  const [status, setStatus] = useState<
    "ready" | "processing" | "error"
  >("ready");

  useEffect(() => {
  positionWindowBottomRight();
}, []);

  function handleSend(content: string) {
    const userMessage: Message = {
      id: Date.now(),
      role: "user",
      content,
    };

    setMessages((previous) => [
      ...previous,
      userMessage,
    ]);

    // Temporary frontend-only response.
    // Actual task planning and execution will be added later.
    setStatus("processing");

    const assistantMessage: Message = {
      id: Date.now() + 1,
      role: "assistant",
      content:
        "Message received. Backend execution will be connected in a later phase.",
    };

    setMessages((previous) => [
      ...previous,
      assistantMessage,
    ]);

    setStatus("ready");
  }

  function handleClear() {
    setMessages([]);
    setStatus("ready");
  }

  return (
    <main className="app-container">
      <Header onClear={handleClear} />

      <StatusBar status={status} />

      <ChatArea messages={messages} />

      <ChatInput onSend={handleSend} />
    </main>
  );
}

export default App;