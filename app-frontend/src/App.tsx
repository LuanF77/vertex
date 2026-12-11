import { useCallback, useRef, useState } from 'react';
import Header from './components/Header';
import NetworkPanel from './components/NetworkPanel';
import NetworkSearch from './components/NetworkSearch';
import type { NetworkSource, NetworkStats } from './types/network';

export default function App() {
  const [status, setStatus] = useState<'empty' | 'loading' | 'ready' | 'error'>('empty');
  const [attempt, setAttempt] = useState(0);
  const [source, setSource] = useState<NetworkSource>({ kind: 'demo' });
  const [stats, setStats] = useState<NetworkStats | null>(null);
  const [error, setError] = useState('');
  const busy = useRef(false);

  function loadNetwork(nextSource: NetworkSource) {
    if (busy.current) return;
    busy.current = true;
    setSource(nextSource);
    setStats(null);
    setError('');
    setStatus('loading');
    setAttempt((value) => value + 1);
  }

  const finishLoading = useCallback((networkStats: NetworkStats) => {
    busy.current = false;
    setStats(networkStats);
    setStatus('ready');
  }, []);

  const failLoading = useCallback((message: string) => {
    busy.current = false;
    setError(message);
    setStatus('error');
  }, []);

  return (
    <div className="app-shell">
      <div className="space-background" aria-hidden="true" />
      <Header />
      <main id="main-content" className={`home-content${status !== 'empty' ? ' has-network' : ''}`} aria-label="Vertex">
        <NetworkSearch busy={status === 'loading'} onGenerate={(criteria, name) => loadNetwork({ kind: 'search', criteria, name })} />
        <NetworkPanel
          key={attempt}
          status={status} source={source} stats={stats} error={error}
          onReady={finishLoading} onError={failLoading} onRetry={() => loadNetwork(source)}
          onImport={(file) => loadNetwork({ kind: 'file', file })}
          onCluster={(network, markovTime) => loadNetwork({ kind: 'cluster', network, markovTime, name: 'Rede clusterizada' })}
          onCancel={() => {
            busy.current = false;
            setStatus('empty');
            setStats(null);
            setError('');
          }}
        />
      </main>
    </div>
  );
}
