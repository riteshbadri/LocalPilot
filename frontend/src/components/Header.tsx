interface HeaderProps {
  onClear: () => void;
  onToggleTodos: () => void;
  todosOpen: boolean;
}

function Header({ onClear, onToggleTodos, todosOpen }: HeaderProps) {
  return (
    <header className="header">
      <div className="brand">
        <div className="brand-icon">L</div>

        <div>
          <h1>Local Pilot</h1>
          <p>Personal desktop assistant</p>
        </div>
      </div>

      <div className="header-actions">
        <button className={`todos-toggle${todosOpen ? " active" : ""}`} onClick={onToggleTodos} title="Open todo list" aria-label="Open todo list">☷</button>
        <button className="clear-button" onClick={onClear} title="Clear conversation" aria-label="Clear conversation">↻</button>
      </div>
    </header>
  );
}

export default Header;
