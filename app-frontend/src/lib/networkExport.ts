import type HeliosNetwork from 'helios-network';

export async function exportNetworkJSON(network: HeliosNetwork) {
  const json = JSON.parse(await network.saveNodeLinkJSON({ format: 'string' }));
  // Renderer buffers are reconstructed by Helios. JSON arrays cannot preserve
  // their native types, so including these attributes breaks visualization on reimport.
  for (const collection of [[json.graph], json.nodes, json.links]) {
    for (const attributes of collection) {
      for (const name of Object.keys(attributes)) {
        if (name.startsWith('_helios_')) delete attributes[name];
      }
    }
  }
  // Helios serializes internal indices as IDs. Restore source IDs so OpenAlex
  // links and saved analyses keep working after export and reimport.
  const ids = new Map<unknown, string>();
  for (const node of json.nodes) {
    if (typeof node._original_ids_ === 'string' && node._original_ids_) ids.set(node.id, node._original_ids_);
  }
  if (ids.size === json.nodes.length && new Set(ids.values()).size === ids.size) {
    for (const node of json.nodes) { node.id = ids.get(node.id); delete node._original_ids_; }
    for (const edge of json.links) { edge.source = ids.get(edge.source) ?? edge.source; edge.target = ids.get(edge.target) ?? edge.target; }
  }
  return new Blob([JSON.stringify(json, null, 2)], { type: 'application/json' });
}

export function exportFilename(source: string | undefined, format: 'json' | 'png') {
  const name = (source ?? 'vertex-helios').replace(/\.(xnet|bxnet|json)$/i, '')
    .replace(/[<>:"/\\|?*\u0000-\u001f]/g, '-').trim().replace(/[. ]+$/, '');
  return `${name || 'vertex-rede'}.${format}`;
}

export function downloadBlob(blob: Blob, filename: string) {
  const url = URL.createObjectURL(blob);
  const link = document.createElement('a');
  link.href = url;
  link.download = filename;
  document.body.append(link);
  link.click();
  link.remove();
  // Leave enough time for the browser to start reading the download.
  window.setTimeout(() => URL.revokeObjectURL(url), 60_000);
}
