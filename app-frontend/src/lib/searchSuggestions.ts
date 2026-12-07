export type SearchEntity = 'authors' | 'institutions';
export type SearchSuggestion = { id: string; display_name: string; hint: string | null };

export async function suggestSearchEntities(entity: SearchEntity, query: string, signal: AbortSignal): Promise<SearchSuggestion[]> {
  const params = new URLSearchParams({ q: query });
  const response = await fetch(`/api/networks/search/suggestions/${entity}?${params}`, { signal });
  if (!response.ok) {
    const data: { detail?: unknown } | null = await response.json().catch(() => null);
    throw new Error(typeof data?.detail === 'string' ? data.detail : 'Não foi possível consultar as sugestões no OpenAlex.');
  }
  return response.json();
}
