import type { RequestUsage } from '../types/network';

export default function NetworkUsage({ usage }: { usage?: RequestUsage }) {
  if (!usage?.requests) return null;
  return (
    <div className="network-usage">
      <span>{usage.requests.toLocaleString('pt-BR')} {usage.requests === 1 ? 'requisição' : 'requisições'} · {usage.pages.toLocaleString('pt-BR')} {usage.pages === 1 ? 'página coletada' : 'páginas coletadas'}</span>
      <span>{usage.credits === null ? 'Créditos não informados pela API' : `${usage.credits.toLocaleString('pt-BR', { maximumFractionDigits: 4 })} créditos reportados${usage.creditsComplete ? '' : ' (parcial)'}`}</span>
      <small>Somente esta execução; não representa o total da conta.</small>
    </div>
  );
}
