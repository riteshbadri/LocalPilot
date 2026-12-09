interface StatusBarProps {
  status: "ready" | "processing" | "error";
  activeTasks?: number;
}

function StatusBar({ status }: StatusBarProps) {
  const labels = {
    ready: "Ready",
    processing: "Processing",
    error: "Something went wrong",
  };

  return (
    <div className="status-container">
      <span className={`status-dot ${status}`} />

      <span className="status-label">
        {status === "processing" ? "Working on it…" : labels[status]}
      </span>
    </div>
  );
}

export default StatusBar;
