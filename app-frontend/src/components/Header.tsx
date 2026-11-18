import { useRef, useState } from 'react';
import Brand from './Brand';

const unavailableItems = [
  {
    label: 'Redes Geradas',
    icon: (
      <svg viewBox="0 0 28 28" fill="none" aria-hidden="true">
        <path d="m3 9 11-6 11 6-11 6L3 9Z M3 14l11 6 11-6 M3 19l11 6 11-6" />
      </svg>
    ),
  },
  {
    label: 'Explorar',
    icon: (
      <svg viewBox="0 0 28 28" fill="none" aria-hidden="true">
        <circle cx="14" cy="14" r="11.5" />
        <path d="m20 8-4 8-8 4 4-8 8-4Z" />
      </svg>
    ),
  },
  {
    label: 'Ajuda',
    icon: (
      <svg viewBox="0 0 28 28" fill="none" aria-hidden="true">
        <circle cx="14" cy="14" r="11.5" />
        <path d="M10.5 10a3.5 3.5 0 0 1 7 0c0 3-3.5 2.5-3.5 6 M14 20h.01" />
      </svg>
    ),
  },
];

export default function Header() {
  const [menuOpen, setMenuOpen] = useState(false);
  const menuButton = useRef<HTMLButtonElement>(null);

  function closeMenu() {
    setMenuOpen(false);
    menuButton.current?.focus();
  }

  return (
    <header
      className="site-header"
      onKeyDown={(event) => {
        if (event.key === 'Escape' && menuOpen) {
          event.preventDefault();
          closeMenu();
        }
      }}
      onBlur={(event) => {
        if (!event.currentTarget.contains(event.relatedTarget)) {
          setMenuOpen(false);
        }
      }}
    >
      <div className="header-inner">
        <Brand />

        <button
          ref={menuButton}
          className="menu-toggle"
          type="button"
          aria-label={menuOpen ? 'Fechar menu de navegação' : 'Abrir menu de navegação'}
          aria-expanded={menuOpen}
          aria-controls="primary-navigation"
          onClick={() => setMenuOpen(!menuOpen)}
        >
          <svg viewBox="0 0 28 28" fill="none" aria-hidden="true">
            {menuOpen ? <path d="m7 7 14 14 M21 7 7 21" /> : <path d="M5 7h18 M5 14h18 M5 21h18" />}
          </svg>
        </button>

        <nav
          id="primary-navigation"
          className={`header-navigation${menuOpen ? ' is-open' : ''}`}
          aria-label="Navegação principal"
        >
          <a className="nav-item is-active" href="/" aria-current="page" onClick={() => setMenuOpen(false)}>
            <svg viewBox="0 0 28 28" fill="none" aria-hidden="true">
              <path d="m3 12 11-9 11 9 M5 10.5V25h6v-9h6v9h6V10.5" />
            </svg>
            <span>Home</span>
          </a>
          {unavailableItems.map(({ label, icon }) => (
            <button
              className="nav-item"
              key={label}
              type="button"
              disabled
              title={`${label} — indisponível nesta versão`}
            >
              {icon}
              <span>{label}</span>
              <span className="unavailable-label">Em breve</span>
            </button>
          ))}
        </nav>

        <div className="profile-area">
          <button
            className="profile-button"
            type="button"
            disabled
            aria-label="Perfil — indisponível nesta versão"
            title="Perfil — indisponível nesta versão"
          >
            <span className="profile-avatar">
              <svg viewBox="0 0 28 28" fill="none" aria-hidden="true">
                <circle cx="14" cy="9" r="5" />
                <path d="M4.5 25v-3c0-7 19-7 19 0v3" />
              </svg>
            </span>
            <svg className="profile-chevron" viewBox="0 0 20 20" fill="none" aria-hidden="true">
              <path d="m4 7 6 6 6-6" />
            </svg>
          </button>
        </div>
      </div>
    </header>
  );
}
