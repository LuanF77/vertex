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
  { id: 'citing', label: 'Quem cita o autor' },
  { id: 'affiliation', label: 'Por afiliação' },
] as const;

type SearchMode = typeof searchModes[number]['id'];

type SearchDraft = {
  query: string;
  authors: EntityFieldValue;
  institutions: EntityFieldValue;
  selectedCountries: string[];
  address: string;
  networkType: 'citation' | 'similarity';
  yearFrom: string;
  yearTo: string;
  markovTime: string;
  similarityMethod: 'tfidf' | 'specter';
};

const emptyDraft: SearchDraft = {
  query: '', authors: { input: '', selected: [] }, institutions: { input: '', selected: [] }, selectedCountries: [], address: '', networkType: 'citation', yearFrom: '', yearTo: '', markovTime: '1', similarityMethod: 'tfidf',
};

export default function NetworkSearch({ busy, onGenerate }: NetworkSearchProps) {
  const [mode, setMode] = useState<SearchMode>('topic');
  const [drafts, setDrafts] = useState<Record<SearchMode, SearchDraft>>({ topic: emptyDraft, author: emptyDraft, citing: emptyDraft, affiliation: emptyDraft });
  const { query, authors, institutions, selectedCountries, address, networkType, yearFrom, yearTo, markovTime, similarityMethod } = drafts[mode];

  function updateDraft(changes: Partial<SearchDraft>) {
    setDrafts((current) => ({ ...current, [mode]: { ...current[mode], ...changes } }));
  }

  const criteria: SearchCriteria = {
    query: query.trim() || undefined,
    network_type: networkType,
    ...(networkType === 'similarity' ? { similarity_method: similarityMethod } : {}),
    markov_time: Number(markovTime),
    year_from: yearFrom ? Number(yearFrom) : undefined,
    year_to: yearTo ? Number(yearTo) : undefined,
    author_ids: mode !== 'citing' && authors.selected.length ? authors.selected.map(({ id }) => id) : undefined,
    cited_author_ids: mode === 'citing' && authors.selected.length ? authors.selected.map(({ id }) => id) : undefined,
    institution_ids: institutions.selected.length ? institutions.selected.map(({ id }) => id) : undefined,
    country_codes: selectedCountries.length ? selectedCountries : undefined,
    address: address.trim() || undefined,
  };
  const pendingSelection = Boolean(authors.input.trim() || institutions.input.trim());
  const affiliationCriteria = [criteria.institution_ids, criteria.country_codes, criteria.address];
  const primaryFilled = mode === 'topic' ? Boolean(criteria.query)
    : mode === 'author' ? Boolean(criteria.author_ids)
    : mode === 'citing' ? Boolean(criteria.cited_author_ids)
    : affiliationCriteria.some(Boolean);
  const validYears = (!yearFrom || (Number(yearFrom) >= 1800 && Number(yearFrom) <= 2100)) && (!yearTo || (Number(yearTo) >= 1800 && Number(yearTo) <= 2100)) && (!yearFrom || !yearTo || Number(yearFrom) <= Number(yearTo));
  const validMarkov = markovTime.trim() !== '' && Number.isFinite(Number(markovTime)) && Number(markovTime) >= 0.01 && Number(markovTime) <= 100;
  const canGenerate = !busy && !pendingSelection && primaryFilled && validYears && validMarkov;
  const hasDraft = Boolean(query || address || authors.input || institutions.input
    || authors.selected.length || institutions.selected.length || selectedCountries.length || yearFrom || yearTo || networkType !== 'citation' || markovTime !== '1');
  const optionalCount = [
    criteria.year_from, criteria.year_to, markovTime !== '1',
    mode !== 'topic' && criteria.query,
    mode !== 'author' && mode !== 'citing' && criteria.author_ids,
    ...(mode === 'affiliation' ? [] : affiliationCriteria),
  ].filter(Boolean).length;
  const countryLimitReached = selectedCountries.length >= MAX_FILTER_VALUES;

  const topicInput = (
    <input id="network-query" name="query" type="search" placeholder="Títulos e resumos"
      autoComplete="off" aria-describedby="query-help" maxLength={500} disabled={busy}
      value={query} onChange={(event) => updateDraft({ query: event.target.value })} />
  );
  const authorField = (
    <SearchEntityField entity="authors" label={mode === 'citing' ? 'Pesquisadores citados' : 'Autor'} placeholder="Nome ou ORCID" value={authors}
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
          onGenerate(criteria, `${networkType === 'similarity' ? 'Similaridade textual' : 'Citações'} · ${mode === 'citing' ? 'Quem cita ' : ''}${name}`);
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
        {(mode === 'author' || mode === 'citing') && (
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
        <fieldset className="search-filter" disabled={busy}>
          <label htmlFor="network-type">Tipo de rede</label>
          <select id="network-type" value={networkType} onChange={(event) => updateDraft({ networkType: event.target.value as 'citation' | 'similarity' })}>
            <option value="citation">Citações</option>
            <option value="similarity">Similaridade textual</option>
          </select>
          {networkType === 'similarity' && <><label htmlFor="similarity-method">Método de similaridade</label><select id="similarity-method" value={similarityMethod} onChange={(event) => updateDraft({ similarityMethod: event.target.value as 'tfidf' | 'specter' })}><option value="tfidf">TF-IDF (textual)</option><option value="specter">SPECTER (semântica, instalação adicional)</option></select><p>Apenas artigos com resumo geram conexões. SPECTER requer instalação adicional e download do modelo.</p></>}
        </fieldset>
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
              <div className="search-filter"><label htmlFor="markov-time">Tempo de Markov (Infomap)</label><input id="markov-time" type="number" min="0.01" max="100" step="any" value={markovTime} onChange={(event) => updateDraft({ markovTime: event.target.value })} /><small>Entre 0,01 e 100. Valores maiores tendem a produzir grupos maiores; menores, grupos menores. Padrão: 1.</small>{!validMarkov && <span role="alert">Informe um valor entre 0,01 e 100.</span>}</div>
              <div className="search-filter"><label htmlFor="year-from">Ano inicial</label><input id="year-from" type="number" min="1800" max="2100" value={yearFrom} onChange={(event) => updateDraft({ yearFrom: event.target.value })} /></div>
              <div className="search-filter"><label htmlFor="year-to">Ano final</label><input id="year-to" type="number" min="1800" max="2100" value={yearTo} onChange={(event) => updateDraft({ yearTo: event.target.value })} /></div>
              {!validYears && <p role="alert">Informe anos entre 1800 e 2100; o ano inicial não pode ser posterior ao final.</p>}
              {mode !== 'topic' && (
                <div className="search-filter">
                  <label htmlFor="network-query">Tópico (títulos e resumos)</label>
                  {topicInput}
                </div>
              )}
              {mode !== 'author' && mode !== 'citing' && authorField}
              {mode !== 'affiliation' && affiliationFields}
            </div>
          </fieldset>
        </details>
      </form>
      <div className="search-options">
        <p id="search-notice" className="search-feedback" role="status">
          {mode === 'citing' && !pendingSelection ? 'Busca artigos que citam qualquer pesquisador selecionado, incluindo possíveis autocitações. Confirme se as correspondências são da pessoa desejada. Tópico, ano e afiliação filtram os artigos citantes; a coleta pode ser demorada e consumir créditos.' : pendingSelection ? 'Selecione uma sugestão de autor ou instituição para gerar a rede.' : networkType === 'similarity' ? 'OpenAlex · similaridade em blocos disponível na coleta persistente.' : 'OpenAlex · todos os artigos encontrados pela consulta, sem corte de quantidade.'}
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
