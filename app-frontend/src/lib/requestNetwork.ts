import HeliosNetwork from 'helios-network';

export async function postRequest(endpoint: string, body: object, signal?: AbortSignal, accept = 'application/json') {
  let response: Response;
  try {
    response = await fetch(endpoint, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json', Accept: accept },
      body: JSON.stringify(body),
      signal,
    });
  } catch (error) {
    if (signal?.aborted) throw error;
    throw new Error('Não foi possível conectar ao backend. Verifique se a API está em execução.');
  }
  if (!response.ok) {
    const data: unknown = await response.json().catch(() => null);
    const detail = data && typeof data === 'object' && 'detail' in data ? data.detail : null;
    throw new Error(typeof detail === 'string' ? detail : 'A API não conseguiu processar a rede. Verifique a consulta ou os nós e as arestas.');
  }
  return response;
}

export async function requestNetwork(endpoint: string, body: object, signal?: AbortSignal) {
  const response = await postRequest(endpoint, body, signal);
  return readNetworkData(await response.json().catch(() => null));
}

export async function readNetworkData(data: unknown) {
  if (!data || typeof data !== 'object' || !('nodes' in data) || !Array.isArray(data.nodes)
    || !data.nodes.length || !('links' in data) || !Array.isArray(data.links)) {
    throw new Error('A API retornou uma rede inválida ou vazia.');
  }
  const metadata: Record<string, unknown> = 'graph' in data && data.graph && typeof data.graph === 'object' && !Array.isArray(data.graph)
    ? data.graph as Record<string, unknown> : {};
  // Helios cannot infer the type of a graph attribute with a null value.
  const graph = Object.fromEntries(Object.entries(metadata).filter(([, value]) => value !== null));
  try {
    return { network: await HeliosNetwork.fromNodeLinkJSON({ ...data, graph }), metadata };
  } catch (error) {
    throw new Error('Não foi possível ler a rede retornada pela API.', { cause: error });
  }
}
