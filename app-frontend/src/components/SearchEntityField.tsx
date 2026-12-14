import { useEffect, useRef, useState } from 'react';
import { suggestSearchEntities, type SearchEntity, type SearchSuggestion } from '../lib/searchSuggestions';
import SearchSelections, { MAX_FILTER_VALUES } from './SearchSelections';

export type EntityFieldValue = { input: string; selected: SearchSuggestion[] };

type Props = {
  entity: SearchEntity;
  label: string;
  placeholder: string;
  value: EntityFieldValue;
  onChange: (value: EntityFieldValue) => void;
  maxSelections?: number;
};

export default function SearchEntityField({ entity, label, placeholder, value, onChange, maxSelections = MAX_FILTER_VALUES }: Props) {
  const input = useRef<HTMLInputElement>(null);
  const [lookup, setLookup] = useState<{ query: string; suggestions?: SearchSuggestion[]; error?: string }>();
  const query = value.input.trim();
  const current = lookup?.query === query ? lookup : undefined;
  const suggestions = current?.suggestions?.filter((suggestion) => !value.selected.some(({ id }) => id === suggestion.id));
  const atLimit = value.selected.length >= maxSelections;
  const id = `search-${entity}`;

  useEffect(() => {
    if (query.length < 2) return;
    const controller = new AbortController();
    const timer = window.setTimeout(async () => {
      try {
        const suggestions = await suggestSearchEntities(entity, query, controller.signal);
        if (!controller.signal.aborted) setLookup({ query, suggestions });
      } catch (error) {
        if (!controller.signal.aborted) {
          setLookup({ query, error: error instanceof Error && error.name !== 'TypeError' ? error.message : 'Não foi possível consultar as sugestões.' });
        }
      }
    }, 350);
    return () => {
      window.clearTimeout(timer);
      controller.abort();
    };
  }, [entity, query]);

  return (
    <div className="search-filter">
      <label htmlFor={id}>{label}</label>
      <input
        ref={input}
        id={id}
        type="search"
        placeholder={placeholder}
        autoComplete="off"
        maxLength={200}
        value={value.input}
        readOnly={atLimit}
        aria-describedby={`${id}-status`}
        onChange={(event) => {
          if (event.target.value.trim() !== query) setLookup(undefined);
          onChange({ ...value, input: event.target.value });
        }}
      />
      <div id={`${id}-status`} className="filter-status" role="status">
        {atLimit && `Limite de ${maxSelections} seleções atingido.`}
        {query.length === 1 && 'Digite pelo menos dois caracteres.'}
        {query.length >= 2 && (current?.error ?? (suggestions
          ? (suggestions.length ? 'Selecione uma sugestão.' : 'Nenhuma nova sugestão encontrada.')
          : 'Buscando sugestões…'))}
      </div>
      {suggestions && suggestions.length > 0 && (
        <ul className="entity-suggestions" aria-label={`Sugestões de ${label.toLowerCase()}`}>
          {suggestions.map((suggestion) => (
            <li key={suggestion.id}>
              <button type="button" onClick={() => {
                onChange({ input: '', selected: [...value.selected, suggestion] });
                setLookup(undefined);
                input.current?.focus();
              }}>
                {suggestion.display_name}
                <small>{suggestion.hint || suggestion.id.split('/').at(-1)}</small>
              </button>
            </li>
          ))}
        </ul>
      )}
      <SearchSelections
        label={`${label} · seleções`}
        items={value.selected.map(({ id, display_name, hint }) => ({ id, name: display_name, hint: hint || id.split('/').at(-1) }))}
        onRemove={(id) => {
          onChange({ ...value, selected: value.selected.filter((suggestion) => suggestion.id !== id) });
          input.current?.focus();
        }}
      />
    </div>
  );
}
