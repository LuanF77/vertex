import { AttributeType } from 'helios-network';
import type HeliosNetwork from 'helios-network';
import type { MapperChannelConfig } from 'helios-web';

export type NodeColorMapping = {
  config: MapperChannelConfig;
  groups: { label: string; count: number; color: string }[];
  groupCount: number;
  range: [number, number] | null;
};

export function getNodeAttributes(network: HeliosNetwork) {
  return network.getNodeAttributeNames().filter((name) => {
    if (name.startsWith('_') || name.startsWith('$')) return false;
    const info = network.getNodeAttributeInfo(name);
    return info?.dimension === 1 && !info.complex && [
      AttributeType.String, AttributeType.Boolean, AttributeType.Float,
      AttributeType.Integer, AttributeType.UnsignedInteger, AttributeType.Double, AttributeType.Category,
    ].includes(info.type);
  }).sort((a, b) => a.localeCompare(b));
}

export function getNodeColorMapping(network: HeliosNetwork, attribute: string, palette: string[]): NodeColorMapping {
  if (attribute !== '$index' && !getNodeAttributes(network).includes(attribute)) {
    throw new Error('Atributo de nós indisponível para cores.');
  }

  let info = network.getNodeAttributeInfo(attribute);
  if (info?.type === AttributeType.String) {
    network.categorizeNodeAttribute(attribute, { sortOrder: 'frequency' });
    info = network.getNodeAttributeInfo(attribute);
  }

  if (info?.type === AttributeType.Category || info?.type === AttributeType.Boolean) {
    const entries = info.type === AttributeType.Boolean
      ? [{ id: 0, label: 'false' }, { id: 1, label: 'true' }]
      : network.getNodeAttributeCategoryDictionary(attribute).entries;
    const counts = network.withBufferAccess(() => {
      const values = network.getNodeAttributeBuffer(attribute).view;
      const result = new Map<number, number>();
      for (const id of network.nodeIndices) {
        const value = values[id];
        result.set(value, (result.get(value) ?? 0) + 1);
      }
      return result;
    }, { nodeIndices: true });
    const activeGroups = entries.map((entry) => ({ ...entry, count: counts.get(entry.id) ?? 0 }))
      .filter((entry) => entry.count > 0)
      .sort((a, b) => b.count - a.count || a.id - b.id);
    if (!palette.length) throw new Error('Paleta de grupos indisponível.');

    // Match Helios's categorical palette capacity. This also keeps unique
    // identifier attributes (e.g. 10k labels) from creating huge color maps.
    const visibleGroups = activeGroups.slice(0, palette.length);
    const groups = visibleGroups.map((group, index) => ({
      label: group.label || 'Sem valor', count: group.count, color: palette[index],
    }));
    const otherCount = network.nodeCount - groups.reduce((total, group) => total + group.count, 0);
    if (otherCount > 0) groups.push({ label: 'Outros / sem valor', count: otherCount, color: '#9ca3af' });
    return {
      config: {
        type: 'categorical', attributes: attribute,
        domain: visibleGroups.map((group) => group.id), range: visibleGroups.map((_, index) => palette[index]),
        defaultValue: '#9ca3af',
        meta: { legendOthersLabel: 'Outros / sem valor' },
      },
      groups, groupCount: activeGroups.length, range: null,
    };
  }

  const range: [number, number] = attribute === '$index' ? [0, network.nodeCount] : network.withBufferAccess(() => {
    const values = network.getNodeAttributeBuffer(attribute).view;
    let min = Infinity;
    let max = -Infinity;
    for (const id of network.nodeIndices) {
      const value = values[id];
      if (!Number.isFinite(value)) continue;
      min = Math.min(min, value);
      max = Math.max(max, value);
    }
    if (!Number.isFinite(min)) throw new Error('O atributo não contém valores numéricos válidos.');
    return [min, max === min ? min + 1 : max];
  }, { nodeIndices: true });

  return {
    config: { type: 'colormap', attributes: attribute, colormap: 'CET_L08-NeonBurst', domain: range, alpha: 1, clamp: true },
    groups: [], groupCount: 0, range,
  };
}
