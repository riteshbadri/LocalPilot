import { useEffect, useRef } from "react";
import MessageBubble, { type Message } from "./MessageBubble";

interface ChatAreaProps {
  messages: Message[];
}

function ChatArea({ messages }: ChatAreaProps) {
  const bottomRef = useRef<HTMLDivElement>(null);

  useEffect(() => {
    bottomRef.current?.scrollIntoView({
      behavior: "smooth",
    });
  }, [messages]);

  return (
    <section className="chat-area">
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
          />
        ))
      )}

      <div ref={bottomRef} />
    </section>
  );
}

export default ChatArea;