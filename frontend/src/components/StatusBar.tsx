interface StatusBarProps {
  status: "ready" | "processing" | "error";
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
        {labels[status]}
      </span>
    </div>
  );
}

export default StatusBar;