import { requestNetwork } from './requestNetwork';

export async function clusterNetwork(network: object, signal?: AbortSignal) {
  return (await requestNetwork('/api/networks/cluster', { network }, signal)).network;
}
