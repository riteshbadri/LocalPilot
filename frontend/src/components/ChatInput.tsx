import { useState, type FormEvent } from "react";

interface ChatInputProps {
  onSend: (message: string) => void;
}

function ChatInput({ onSend }: ChatInputProps) {
  const [input, setInput] = useState("");

  function handleSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();

    const message = input.trim();

    if (!message) {
      return;
    }

    onSend(message);
    setInput("");
  }

  return (
    <form className="chat-input-container" onSubmit={handleSubmit}>
      <input
        type="text"
        value={input}
        onChange={(event) => setInput(event.target.value)}
        placeholder="Tell LocalPilot what to do..."
        aria-label="Message LocalPilot"
      />

      <button
        type="submit"
        className="send-button"
        disabled={!input.trim()}
        aria-label="Send message"
      >
        ↑
      </button>
    </form>
  );
}

export default ChatInput;