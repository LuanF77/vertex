import type { SearchProgress } from '../types/network';
import NetworkUsage from './NetworkUsage';

export default function NetworkProgress({ progress }: { progress: SearchProgress | null }) {
  const stage = progress?.stage ?? 'collecting';
  const labels = {
    collecting: 'Coletando todos os artigos no OpenAlex',
    collecting_author: 'Identificando trabalhos do pesquisador citado',
    collecting_citers: 'Coletando artigos que citam esses trabalhos',
    waiting: 'Aguardando liberação do OpenAlex',
    building: 'Construindo as conexões entre os artigos',
    clustering: 'Identificando e nomeando os grupos da rede',
    transferring: 'Recebendo a rede completa',
    rendering: 'Preparando a visualização 3D',
  };
  const completed = progress?.completed ?? 0;
  const total = progress?.total;
  const determinate = (stage === 'collecting' || stage === 'collecting_author' || stage === 'waiting') && typeof total === 'number' && total > 0;
  return (
    <div className="network-progress">
      <label htmlFor="network-generation-progress">{labels[stage]}</label>
      <progress id="network-generation-progress" max={determinate ? total : 1} value={determinate ? completed : undefined} />
      <p role="status" aria-live="polite">
        {determinate
          ? `${completed.toLocaleString('pt-BR')} de ${total.toLocaleString('pt-BR')} artigos · ${(Math.min(1, completed / total) * 100).toLocaleString('pt-BR', { maximumFractionDigits: 1 })}% da coleta`
          : stage === 'collecting_citers' ? `${completed.toLocaleString('pt-BR')} artigos citantes distintos coletados; total ainda desconhecido.` : stage === 'collecting' || stage === 'collecting_author' ? 'Consultando o total de resultados…' : 'Processamento em andamento…'}
      </p>
      {stage === 'waiting' && progress?.retryAt && (
        <p className="network-wait-message">
          {progress.waitReason === 'new_account' ? 'Pausa solicitada para conta nova. ' : 'Pausa temporária solicitada pela API. '}
          Retomada a partir de {new Date(progress.retryAt).toLocaleString('pt-BR')}.
          {' '}Os artigos já coletados serão mantidos.
        </p>
      )}
      <NetworkUsage usage={progress?.usage} />
    </div>
  );
}
