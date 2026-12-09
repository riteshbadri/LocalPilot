import { useEffect, useState, type FormEvent } from "react";
import { createTodo, deleteTodo, getTodos, updateTodo, type TodoItem } from "../services/tasks";

interface TodoPanelProps { onClose: () => void }

function TodoPanel({ onClose }: TodoPanelProps) {
  const [todos, setTodos] = useState<TodoItem[]>([]);
  const [title, setTitle] = useState("");
  const [editing, setEditing] = useState<number | null>(null);
  const [editTitle, setEditTitle] = useState("");
  const [error, setError] = useState("");

  async function refresh() {
    try { setTodos(await getTodos()); setError(""); }
    catch (reason) { setError(reason instanceof Error ? reason.message : "Could not load todos."); }
  }

  useEffect(() => { void refresh(); }, []);

  async function add(event: FormEvent) {
    event.preventDefault();
    if (!title.trim()) return;
    try { await createTodo(title.trim()); setTitle(""); await refresh(); }
    catch (reason) { setError(reason instanceof Error ? reason.message : "Could not add todo."); }
  }

  async function toggle(todo: TodoItem) {
    try { await updateTodo(todo.todo_id, { completed: !todo.completed }); await refresh(); }
    catch (reason) { setError(reason instanceof Error ? reason.message : "Could not update todo."); }
  }

  async function remove(todo: TodoItem) {
    try { await deleteTodo(todo.todo_id); await refresh(); }
    catch (reason) { setError(reason instanceof Error ? reason.message : "Could not delete todo."); }
  }

  async function saveEdit(todo: TodoItem) {
    try { await updateTodo(todo.todo_id, { title: editTitle.trim() }); setEditing(null); await refresh(); }
    catch (reason) { setError(reason instanceof Error ? reason.message : "Could not edit todo."); }
  }

  return (
    <aside className="todo-panel" aria-label="Todo list">
      <div className="todo-panel-header"><div><h2>My todos</h2><p>Personal checklist</p></div><button onClick={onClose} aria-label="Close todos">×</button></div>
      <form className="todo-add-form" onSubmit={add}>
        <input value={title} onChange={(event) => setTitle(event.target.value)} placeholder="Add a todo…" aria-label="New todo" />
        <button type="submit" disabled={!title.trim()}>Add</button>
      </form>
      {error && <p className="todo-error">{error}</p>}
      <div className="todo-list">
        {todos.length === 0 && !error ? <p className="todo-empty">Your list is empty. Add something to get started.</p> : todos.map((todo) => (
          <div className={`todo-row${todo.completed ? " completed" : ""}`} key={todo.todo_id}>
            <input type="checkbox" checked={Boolean(todo.completed)} onChange={() => void toggle(todo)} aria-label={`Mark ${todo.title} ${todo.completed ? "active" : "complete"}`} />
            {editing === todo.todo_id ? <input className="todo-edit-input" value={editTitle} onChange={(event) => setEditTitle(event.target.value)} aria-label="Edit todo" /> : <span className="todo-title">{todo.title}</span>}
            {editing === todo.todo_id ? <button onClick={() => void saveEdit(todo)} title="Save todo">✓</button> : <button onClick={() => { setEditing(todo.todo_id); setEditTitle(todo.title); }} title="Edit todo">✎</button>}
            <button className="todo-delete" onClick={() => void remove(todo)} title="Delete todo">×</button>
          </div>
        ))}
      </div>
    </aside>
  );
}

export default TodoPanel;
