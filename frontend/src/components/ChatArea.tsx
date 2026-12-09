import { useEffect, useRef } from "react";
import MessageBubble, { type Message } from "./MessageBubble";

interface ChatAreaProps {
  messages: Message[];
  onCancel?: (taskId: string) => void;
  onApproval?: (taskId: string, approvalId: string, approved: boolean) => void;
}

function ChatArea({ messages, onCancel, onApproval }: ChatAreaProps) {
  const bottomRef = useRef<HTMLDivElement>(null);
  const containerRef = useRef<HTMLElement>(null);
  const shouldFollow = useRef(true);
  const lastUserMessage = useRef<number | null>(null);

  useEffect(() => {
    const newestUserMessage = [...messages].reverse().find((message) => message.role === "user");
    if (newestUserMessage && newestUserMessage.id !== lastUserMessage.current) {
      lastUserMessage.current = newestUserMessage.id;
      shouldFollow.current = true;
    }
    if (shouldFollow.current) {
      containerRef.current?.scrollTo({ top: containerRef.current.scrollHeight, behavior: "smooth" });
    }
  }, [messages]);

  return (
    <section
      className="chat-area"
      ref={containerRef}
      onScroll={(event) => {
        const element = event.currentTarget;
        shouldFollow.current = element.scrollHeight - element.scrollTop - element.clientHeight < 80;
      }}
    >
      {messages.length === 0 ? (
        <div className="welcome-message">
          <h2>How can I help?</h2>
          <p>
            Tell Local Pilot what you want to do on your desktop.
          </p>
        </div>
      ) : (
        messages.map((message) => (
          <MessageBubble
            key={message.id}
            message={message}
            onCancel={onCancel}
            onApproval={onApproval}
          />
        ))
      )}

      <div ref={bottomRef} />
    </section>
  );
}

export default ChatArea;
