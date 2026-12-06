interface HeaderProps {
  onClear: () => void;
}

function Header({ onClear }: HeaderProps) {
  return (
    <header className="header">
      <div className="brand">
        <div className="brand-icon">L</div>

        <div>
          <h1>Local Pilot</h1>
          <p>Personal desktop assistant</p>
        </div>
      </div>

      <button
        className="clear-button"
        onClick={onClear}
        title="Clear conversation"
        aria-label="Clear conversation"
      >
        ↻
      </button>
    </header>
  );
}

export default Header;