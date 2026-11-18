import HeliosNetwork, { AttributeType } from 'helios-network';

// Default example from helios-web/docs/app/main.js, also used by
// https://heliosweb.io/app/: Watts–Strogatz, 10k nodes, seed 1.
export const DEMO_OPTIONS = {
  nodeCount: 10_000,
  neighborLevel: 2,
  rewiringProbability: .006,
  seed: 1,
  directed: false,
};

export const DEMO_LAYOUT = {
  type: 'gpu-force',
  options: {
    mode: '3d',
    center: [0, 0, 0],
    radius: 220 * Math.sqrt(DEMO_OPTIONS.nodeCount / 1000),
    depth: 140,
    outputScale: 6.5,
    rotationDamping: .6,
    eta: .4,
    damping: .82,
    maxStep: 2.5,
    linkDistance: 1,
    kRepulsion: 1,
    kAttraction: .62,
    kGravity: .001,
    forceNormalizationType: 'local-degree',
  },
};

export async function createDemoNetwork() {
  const network = await HeliosNetwork.generateWattsStrogatz(DEMO_OPTIONS);
  try {
    network.defineNodeAttribute('weight', AttributeType.Float);
    network.defineNodeAttribute('category', AttributeType.String);
    network.defineNodeAttribute('label', AttributeType.String);
    network.defineEdgeAttribute('intensity', AttributeType.Float);

    const nodes = network.withBufferAccess(() => {
      const ids = Uint32Array.from(network.nodeIndices);
      const weights = network.getNodeAttributeBuffer('weight').view;
      for (const id of ids) weights[id] = Math.random();
      return ids;
    }, { nodeIndices: true });

    for (const [index, id] of nodes.entries()) {
      const bucket = Math.min(7, Math.floor(index / nodes.length * 8));
      network.setNodeStringAttribute('category', id, `category${bucket + 1}`);
      network.setNodeStringAttribute('label', id, `node-${index}`);
    }
    network.categorizeNodeAttribute('category', { sortOrder: 'frequency' });
    network.withBufferAccess(() => {
      const intensities = network.getEdgeAttributeBuffer('intensity').view;
      for (const id of network.edgeIndices) intensities[id] = Math.random();
    }, { edgeIndices: true });
    return network;
  } catch (error) {
    network.dispose();
    throw error;
  }
}
