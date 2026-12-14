export const ARTICLE_COLUMNS = ['id', 'title', 'doi', 'abstract', 'publication_year', 'authors', 'institutions', 'cited_by_count', 'ClusterName', 'degree', 'betweenness'];

export function analysisCsv(rows: Record<string, unknown>[], columns: string[]) {
  const cell = (value: unknown) => `"${String(value ?? '').replace(/^[=+@\-\t\r]/, "'$&").replace(/"/g, '""')}"`;
  return new Blob(['\ufeff', [columns.map(cell).join(','), ...rows.map((row) => columns.map((key) => cell(row[key])).join(','))].join('\r\n')], { type: 'text/csv;charset=utf-8' });
}
