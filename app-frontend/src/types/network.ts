export type NetworkStats = {
  nodeCount: number;
  edgeCount: number;
  search?: SearchSummary;
};

export type SearchSummary = {
  totalResults: number;
  isolatedPapers: number;
  disconnectedPapers: number;
  clusterCount: number;
  usage?: RequestUsage;
};

export type RequestUsage = {
  requests: number;
  pages: number;
  credits: number | null;
  creditsComplete: boolean;
};

export type SearchProgress = {
  stage: 'collecting' | 'waiting' | 'building' | 'clustering' | 'transferring' | 'rendering';
  completed: number | null;
  total: number | null;
  retryAt?: string;
  retryAfter?: number;
  waitReason?: 'new_account' | 'rate_limit' | 'temporary';
  usage?: RequestUsage;
};

export type NetworkSource =
  | { kind: 'demo' }
  | { kind: 'file'; file: File }
  | { kind: 'search'; query: string }
  | { kind: 'cluster'; network: object; name: string };

export function networkSourceName(source: NetworkSource) {
  if (source.kind === 'file') return source.file.name;
  if (source.kind === 'search') return source.query;
  if (source.kind === 'cluster') return source.name;
  return 'Watts–Strogatz · Helios-Web';
}
