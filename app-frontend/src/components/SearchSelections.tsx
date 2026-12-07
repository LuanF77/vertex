export const MAX_FILTER_VALUES = 100;

type Selection = { id: string; name: string; hint?: string | null };

type Props = {
  label: string;
  items: Selection[];
  onRemove: (id: string) => void;
};

export default function SearchSelections({ label, items, onRemove }: Props) {
  if (!items.length) return null;

  return (
    <ul className="search-selections" aria-label={label}>
      {items.map(({ id, name, hint }) => (
        <li key={id}>
          <span>{name}{hint && <small>{hint}</small>}</span>
          <button type="button" aria-label={`Remover ${name}${hint ? ` (${hint})` : ''}`} onClick={() => onRemove(id)}>
            <span aria-hidden="true">×</span>
          </button>
        </li>
      ))}
    </ul>
  );
}
