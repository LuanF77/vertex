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

export type SearchCriteria = {
  query?: string;
  network_type?: 'citation' | 'similarity';
  similarity_method?: 'tfidf' | 'specter';
  markov_time?: number;
  year_from?: number;
  year_to?: number;
  author_ids?: string[];
  cited_author_id?: string;
  cited_author_ids?: string[];
  institution_ids?: string[];
  country_codes?: string[];
  address?: string;
};

export type RequestUsage = {
  requests: number;
  pages: number;
  credits: number | null;
  creditsComplete: boolean;
};

export type SearchProgress = {
  stage: 'collecting' | 'collecting_author' | 'collecting_citers' | 'waiting' | 'building' | 'clustering' | 'transferring' | 'rendering';
  completed: number | null;
  total: number | null;
  retryAt?: string;
  retryAfter?: number;
  waitReason?: 'new_account' | 'rate_limit' | 'temporary';
  usage?: RequestUsage;
};

export type NetworkSource =
  | { kind: 'demo' }
  | { kind: 'file'; file: File; mode?: string; collection?:string }
  | { kind: 'search'; criteria: SearchCriteria; name: string }
  | { kind: 'cluster'; network: object; name: string; markovTime: number };

export function networkSourceName(source: NetworkSource) {
  if (source.kind === 'file') return source.file.name;
  if (source.kind === 'search' || source.kind === 'cluster') return source.name;
  return 'Watts–Strogatz · Helios-Web';
}
