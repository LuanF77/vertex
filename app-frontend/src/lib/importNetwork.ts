import HeliosNetwork from 'helios-network';

export type NetworkFile = Pick<File, 'name' | 'arrayBuffer'>;

export async function importNetworkFile(file: NetworkFile) {
  const format = file.name.split('.').at(-1)?.toLowerCase();
  if (!['xnet', 'bxnet', 'json'].includes(format ?? '')) {
    throw new Error('Escolha um arquivo .xnet, .bxnet ou .json.');
  }

  let buffer: ArrayBuffer;
  try {
    buffer = await file.arrayBuffer();
  } catch {
    throw new Error('Não foi possível ler o arquivo selecionado. Selecione-o novamente.');
  }
  if (!buffer.byteLength) throw new Error('O arquivo está vazio.');

  let network: HeliosNetwork;
  try {
    const bytes = new Uint8Array(buffer);
    if (format === 'json') {
      const json: unknown = JSON.parse(new TextDecoder().decode(bytes));
      if (!json || typeof json !== 'object' || !('nodes' in json) || !Array.isArray(json.nodes)) {
        throw new Error('JSON sem coleção de nós.');
      }
      network = await HeliosNetwork.fromNodeLinkJSON(json);
    } else {
      network = format === 'xnet'
        ? await HeliosNetwork.fromXNet(bytes)
        : await HeliosNetwork.fromBXNet(bytes);
    }
  } catch (error) {
    console.error('Falha ao ler arquivo de rede.', error);
    throw new Error(format === 'json'
      ? 'JSON inválido ou incompatível. Use uma rede com nodes e links (ou edges).'
      : `Não foi possível ler o arquivo ${format!.toUpperCase()}. Verifique se ele é uma rede válida nesse formato.`);
  }

  if (!network.nodeCount) {
    network.dispose();
    throw new Error('O arquivo não contém nós para exibir.');
  }
  return network;
}
