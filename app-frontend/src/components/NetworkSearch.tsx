import { useState } from 'react';
import { countries } from '../lib/countries';
import type { SearchCriteria } from '../types/network';
import SearchEntityField, { type EntityFieldValue } from './SearchEntityField';
import SearchSelections, { MAX_FILTER_VALUES } from './SearchSelections';

type NetworkSearchProps = {
  busy: boolean;
  onGenerate: (criteria: SearchCriteria, name: string) => void;
};

const searchModes = [
  { id: 'topic', label: 'Por tópico' },
  { id: 'author', label: 'Por autor' },
  { id: 'affiliation', label: 'Por afiliação' },
] as const;

type SearchMode = typeof searchModes[number]['id'];

type SearchDraft = {
  query: string;
  authors: EntityFieldValue;
  institutions: EntityFieldValue;
  selectedCountries: string[];
  address: string;
};

const emptyDraft: SearchDraft = {
  query: '', authors: { input: '', selected: [] }, institutions: { input: '', selected: [] }, selectedCountries: [], address: '',
};

export default function NetworkSearch({ busy, onGenerate }: NetworkSearchProps) {
  const [mode, setMode] = useState<SearchMode>('topic');
  const [drafts, setDrafts] = useState<Record<SearchMode, SearchDraft>>({ topic: emptyDraft, author: emptyDraft, affiliation: emptyDraft });
  const { query, authors, institutions, selectedCountries, address } = drafts[mode];

  function updateDraft(changes: Partial<SearchDraft>) {
    setDrafts((current) => ({ ...current, [mode]: { ...current[mode], ...changes } }));
  }

  const criteria: SearchCriteria = {
    query: query.trim() || undefined,
    author_ids: authors.selected.length ? authors.selected.map(({ id }) => id) : undefined,
    institution_ids: institutions.selected.length ? institutions.selected.map(({ id }) => id) : undefined,
    country_codes: selectedCountries.length ? selectedCountries : undefined,
    address: address.trim() || undefined,
  };
  const pendingSelection = Boolean(authors.input.trim() || institutions.input.trim());
  const affiliationCriteria = [criteria.institution_ids, criteria.country_codes, criteria.address];
  const primaryFilled = mode === 'topic' ? Boolean(criteria.query)
    : mode === 'author' ? Boolean(criteria.author_ids)
    : affiliationCriteria.some(Boolean);
  const canGenerate = !busy && !pendingSelection && primaryFilled;
  const hasDraft = Boolean(query || address || authors.input || institutions.input
    || authors.selected.length || institutions.selected.length || selectedCountries.length);
  const optionalCount = [
    mode !== 'topic' && criteria.query,
    mode !== 'author' && criteria.author_ids,
    ...(mode === 'affiliation' ? [] : affiliationCriteria),
  ].filter(Boolean).length;
  const countryLimitReached = selectedCountries.length >= MAX_FILTER_VALUES;

  const topicInput = (
    <input id="network-query" name="query" type="search" placeholder="Títulos e resumos"
      autoComplete="off" aria-describedby="query-help" maxLength={500} disabled={busy}
      value={query} onChange={(event) => updateDraft({ query: event.target.value })} />
  );
  const authorField = (
    <SearchEntityField entity="authors" label="Autor" placeholder="Nome ou ORCID" value={authors}
      onChange={(value) => updateDraft({ authors: value })} />
  );
  const affiliationFields = (
    <>
      <SearchEntityField entity="institutions" label="Instituição" placeholder="Nome ou sigla" value={institutions}
        onChange={(value) => updateDraft({ institutions: value })} />
      <div className="search-filter">
        <label htmlFor="search-country">País da afiliação</label>
        <select id="search-country" value="" disabled={countryLimitReached} onChange={(event) => {
          const code = event.target.value;
          if (code && !selectedCountries.includes(code)) updateDraft({ selectedCountries: [...selectedCountries, code] });
        }}>
          <option value="" disabled>{countryLimitReached ? `Limite de ${MAX_FILTER_VALUES} seleções atingido` : 'Adicionar país'}</option>
          {countries.filter(({ code }) => !selectedCountries.includes(code))
            .map(({ code, name }) => <option key={code} value={code}>{name}</option>)}
        </select>
        <SearchSelections
          label="Países selecionados"
          items={countries.filter(({ code }) => selectedCountries.includes(code)).map(({ code, name }) => ({ id: code, name }))}
          onRemove={(code) => updateDraft({ selectedCountries: selectedCountries.filter((selectedCode) => selectedCode !== code) })}
        />
      </div>
      <div className="search-filter">
        <label htmlFor="search-address">Endereço da afiliação</label>
        <input id="search-address" type="search" placeholder="Cidade, departamento ou texto da afiliação" maxLength={500}
          value={address} onChange={(event) => updateDraft({ address: event.target.value })} />
      </div>
    </>
  );

  return (
    <div className="search-area">
      <form
        className="network-search"
        data-mode={mode}
        aria-label="Pesquisa de artigos"
        aria-busy={busy}
        onReset={(event) => {
          event.preventDefault();
          if (busy) return;
          setDrafts((current) => ({ ...current, [mode]: emptyDraft }));
          event.currentTarget.querySelector<HTMLInputElement>('input[type="search"]')?.focus();
        }}
        onSubmit={(event) => {
          event.preventDefault();
          if (!canGenerate) return;
          const name = [
            criteria.query,
            authors.selected.length > 1 ? `${authors.selected.length} autores` : authors.selected[0]?.display_name,
            institutions.selected.length > 1 ? `${institutions.selected.length} instituições` : institutions.selected[0]?.display_name,
            selectedCountries.length > 1 ? `${selectedCountries.length} países` : countries.find(({ code }) => code === selectedCountries[0])?.name,
            criteria.address,
          ].filter(Boolean).join(' · ');
          onGenerate(criteria, name);
        }}
      >
        <fieldset className="search-modes" disabled={busy}>
          <legend className="sr-only">Tipo de busca</legend>
          {searchModes.map(({ id, label }) => (
            <label key={id}>
              <input className="sr-only" type="radio" name="search-mode" checked={mode === id} onChange={() => setMode(id)} />
              <span>{label}</span>
            </label>
          ))}
        </fieldset>
        {mode === 'topic' && (
          <div className="search-field">
            <label className="sr-only" htmlFor="network-query">Tópico (títulos e resumos)</label>
            <svg className="search-icon" viewBox="0 0 32 32" fill="none" aria-hidden="true">
              <circle cx="13.5" cy="13.5" r="10.5" />
              <path d="m21.5 21.5 8 8" />
            </svg>
            {topicInput}
          </div>
        )}
        {mode === 'author' && (
          <fieldset className="search-primary-author" disabled={busy}>
            {authorField}
          </fieldset>
        )}
        {mode === 'affiliation' && (
          <fieldset className="search-primary-affiliation search-filter-grid" disabled={busy}>
            <legend className="sr-only">Critérios de afiliação</legend>
            {affiliationFields}
          </fieldset>
        )}
        <div className="search-actions">
          <button className="generate-button" type="submit" disabled={!canGenerate}>
            <svg viewBox="0 0 36 36" fill="none" aria-hidden="true">
              <path d="m7 24 17-17 5 23L7 24Z" />
              <circle cx="7" cy="24" r="4" />
              <circle cx="24" cy="7" r="4" />
              <circle cx="29" cy="30" r="4" />
            </svg>
            <span>{busy ? 'Carregando…' : 'Gerar rede'}</span>
          </button>
          <button className="clear-search-button" type="reset" disabled={busy || !hasDraft}>Limpar busca</button>
        </div>
        <details className="search-filters">
          <summary>Filtros opcionais{optionalCount > 0 && ` (${optionalCount})`}</summary>
          <fieldset disabled={busy}>
            <legend className="sr-only">Filtros da pesquisa</legend>
            <p className="filter-instructions">As seleções no mesmo campo são alternativas (OR). Os campos preenchidos são combinados com AND.</p>
            <div className="search-filter-grid">
              {mode !== 'topic' && (
                <div className="search-filter">
                  <label htmlFor="network-query">Tópico (títulos e resumos)</label>
                  {topicInput}
                </div>
              )}
              {mode !== 'author' && authorField}
              {mode !== 'affiliation' && affiliationFields}
            </div>
          </fieldset>
        </details>
      </form>
      <div className="search-options">
        <p id="search-notice" className="search-feedback" role="status">
          {pendingSelection ? 'Selecione uma sugestão de autor ou instituição para gerar a rede.' : 'OpenAlex · todos os artigos encontrados pela consulta, sem corte de quantidade.'}
        </p>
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
        <p>Para combinar tópico e endereço, preencha os dois campos. Exemplo: <code>"machine learning"</code> no tópico e <code>"São Paulo"</code> no endereço.</p>
        <p><a href="https://help.openalex.org/api/searching/" target="_blank" rel="noreferrer">Consultar a sintaxe do OpenAlex</a></p>
      </details>
    </div>
  );
}
