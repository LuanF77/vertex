import type HeliosNetwork from 'helios-network';

export function retainLargestConnectedComponent(network: HeliosNetwork, mode = 'giant') {
  if(mode==='all')return;
  const isolated = network.withBufferAccess(() => {
    const connected = new Uint8Array(network.nodeCapacity);
    const edges = network.edgesView;
    for (const edge of network.edgeIndices) {
      connected[edges[edge * 2]] = 1;
      connected[edges[edge * 2 + 1]] = 1;
    }
    return network.nodeIndices.filter(node => !connected[node]);
  }, { nodeIndices: true, edgeIndices: true, edgesView: true });

  if (isolated.length === network.nodeCount) {
    throw new Error('A rede não possui nós conectados por arestas.');
  }
  if (isolated.length) network.removeNodes(isolated);
  if(mode==='connected') return;

  // Weak connectivity preserves citation targets with no outgoing edges.
  const { nodeIndices, valuesByNode, componentCount } = network.measureConnectedComponents({ mode: 'weak' });
  if (componentCount <= 1) return;
  const counts = new Map<number, number>();
  for (const node of nodeIndices) {
    const component = valuesByNode[node];
    counts.set(component, (counts.get(component) ?? 0) + 1);
  }
  let largest = 0;
  let largestSize = 0;
  for (const [component, size] of counts) {
    if (size > largestSize) {
      largest = component;
      largestSize = size;
    }
  }
  network.removeNodes(nodeIndices.filter(node => valuesByNode[node] !== largest));
}
