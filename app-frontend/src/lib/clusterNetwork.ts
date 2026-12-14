import { requestNetwork } from './requestNetwork';

export async function clusterNetwork(network: object, signal?: AbortSignal, markovTime = 1) {
  return (await requestNetwork('/api/networks/cluster', { network, markov_time: markovTime, ...('graph' in network && typeof network.graph === 'object' && network.graph !== null && 'relation' in network.graph && network.graph.relation === 'similarity' ? { weights: 'weight' } : {}) }, signal)).network;
}
