import { AttributeType } from 'helios-network';
import type HeliosNetwork from 'helios-network';

export type ArticleDetails = { id: string; title: string; doi: string; abstract: string; landingPage: string };

function nodeText(network: HeliosNetwork, name: string, index: number): string {
  const info = network.getNodeAttributeInfo(name);
  if (!info || info.dimension !== 1) return '';
  if (info.type === AttributeType.String) return network.getNodeStringAttribute(name, index) || '';
  if (info.type === AttributeType.Category) {
    const value = network.withBufferAccess(() => network.getNodeAttributeBuffer(name).view[index]);
    return network.getNodeAttributeCategoryDictionary(name).entries.find((entry) => entry.id === value)?.label || '';
  }
  return '';
}

export function articleFromNode(network: HeliosNetwork, index: number): ArticleDetails {
  return {
    id: nodeText(network, '_original_ids_', index) || nodeText(network, 'id', index),
    title: nodeText(network, 'title', index) || nodeText(network, 'label', index),
    doi: nodeText(network, 'doi', index),
    abstract: nodeText(network, 'abstract', index),
    landingPage: nodeText(network, 'landing_page_url', index),
  };
}

export function openAlexWorkId(id: string): string | null {
  const match = /^(?:https:\/\/openalex\.org\/)?(W\d+)$/.exec(id);
  return match?.[1] || null;
}

export function safeWebUrl(value: string): string | null {
  try {
    const url = new URL(value);
    return (url.protocol === 'http:' || url.protocol === 'https:') && !url.username && !url.password ? url.href : null;
  } catch { return null; }
}

export function doiUrl(value: string): string | null {
  const doi = value.trim().replace(/^https?:\/\/(?:dx\.)?doi\.org\//i, '').replace(/^doi:\s*/i, '');
  return /^10\.\d{4,9}\/\S+$/i.test(doi) ? `https://doi.org/${doi}` : null;
}
