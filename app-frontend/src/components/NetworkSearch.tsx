import { useState } from 'react';

type NetworkSearchProps = {
  busy: boolean;
  onGenerate: (query: string) => void;
};

export default function NetworkSearch({ busy, onGenerate }: NetworkSearchProps) {
  const [query, setQuery] = useState('');

  return (
    <div className="search-area">
      <form
        className="network-search"
        aria-label="Pesquisa de artigos"
        aria-busy={busy}
        onSubmit={(event) => {
          event.preventDefault();
          if (query.trim() && !busy) onGenerate(query.trim());
        }}
      >
        <div className="search-field">
          <label className="sr-only" htmlFor="network-query">Tema da pesquisa</label>
          <svg className="search-icon" viewBox="0 0 32 32" fill="none" aria-hidden="true">
            <circle cx="13.5" cy="13.5" r="10.5" />
            <path d="m21.5 21.5 8 8" />
          </svg>
          <input
            id="network-query"
            name="query"
            type="search"
            placeholder="Digite sua pesquisa..."
            autoComplete="off"
            required
            disabled={busy}
            aria-describedby="search-notice query-help"
            maxLength={500}
            value={query}
            onChange={(event) => {
              setQuery(event.target.value);
            }}
          />
        </div>
        <button className="generate-button" type="submit" disabled={!query.trim() || busy}>
          <svg viewBox="0 0 36 36" fill="none" aria-hidden="true">
            <path d="m7 24 17-17 5 23L7 24Z" />
            <circle cx="7" cy="24" r="4" />
            <circle cx="24" cy="7" r="4" />
            <circle cx="29" cy="30" r="4" />
          </svg>
          <span>{busy ? 'Carregando…' : 'Gerar rede'}</span>
        </button>
      </form>
      <div className="search-options">
        <p id="search-notice" className="search-feedback">OpenAlex · títulos e resumos · todos os artigos encontrados pela consulta, sem corte de quantidade.</p>
      </div>
      <details className="query-help" id="query-help">
        <summary>Como pesquisar: AND, OR e aspas</summary>
        <ul>
          <li><strong>AND</strong> exige os dois termos: <code>cancer AND immunotherapy</code>.</li>
          <li><strong>OR</strong> aceita pelo menos um dos termos: <code>cancer OR tumor</code>.</li>
          <li><strong>Aspas duplas</strong> buscam as palavras juntas, na ordem informada: <code>"machine learning"</code>.</li>
          <li><strong>Parênteses</strong> agrupam alternativas: <code>(cancer OR tumor) AND "machine learning"</code>.</li>
        </ul>
        <p>Escreva AND e OR em maiúsculas. Sem operador entre palavras, o OpenAlex considera AND. AND é avaliado antes de OR; use parênteses para definir outra combinação.</p>
        <p><a href="https://help.openalex.org/api/searching/" target="_blank" rel="noreferrer">Consultar a sintaxe do OpenAlex</a></p>
      </details>
    </div>
  );
}
