export interface Message {
  id: number;
  role: "user" | "assistant";
  content: string;
  taskId?: string;
  taskStatus?:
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
  approvalId?: string;
}

interface MessageBubbleProps {
  message: Message;
  onCancel?: (taskId: string) => void;
  onApproval?: (taskId: string, approvalId: string, approved: boolean) => void;
}

function MessageBubble({ message, onCancel, onApproval }: MessageBubbleProps) {
  const cancellable = ["pending", "planning", "running"].includes(
    message.taskStatus ?? "",
  );

  return (
    <div className={`message-row ${message.role}`}>
      <div className={`message-bubble ${message.role}`}>
        {message.content}
        {message.taskId && cancellable && onCancel && (
          <button
            type="button"
            className="cancel-task-button"
            onClick={() => onCancel(message.taskId!)}
          >
            Cancel task
          </button>
        )}
        {message.taskId && message.approvalId && onApproval && (
          <div className="approval-actions">
            <button
              type="button"
              className="approve-task-button"
              onClick={() => onApproval(message.taskId!, message.approvalId!, true)}
            >
              Approve
            </button>
            <button
              type="button"
              className="reject-task-button"
              onClick={() => onApproval(message.taskId!, message.approvalId!, false)}
            >
              Reject
            </button>
          </div>
        )}
      </div>
    </div>
  );
}

export default MessageBubble;
