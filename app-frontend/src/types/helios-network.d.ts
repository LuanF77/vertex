// Only the public network API used here: the package does not ship its own
// declarations, and the renderer's companion types omit buffer access scopes.
declare module 'helios-network' {
  export const AttributeType: {
    readonly String: number; readonly Boolean: number; readonly Float: number;
    readonly Integer: number; readonly UnsignedInteger: number; readonly Double: number; readonly Category: number;
  };

  export default class HeliosNetwork {
    static create(options?: { directed?: boolean }): Promise<HeliosNetwork>;
    static fromXNet(source: Uint8Array): Promise<HeliosNetwork>;
    static fromBXNet(source: Uint8Array): Promise<HeliosNetwork>;
    static fromNodeLinkJSON(source: object): Promise<HeliosNetwork>;
    static generateWattsStrogatz(options: {
      nodeCount: number;
      neighborLevel: number;
      rewiringProbability: number;
      seed: number;
      directed: boolean;
    }): Promise<HeliosNetwork>;
    readonly nodeCount: number;
    readonly edgeCount: number;
    readonly nodeCapacity: number;
    readonly nodeIndices: Uint32Array;
    readonly edgeIndices: Uint32Array;
    readonly edgesView: Uint32Array;
    addNodes(count: number): Uint32Array;
    removeNodes(indices: number[] | Uint32Array): void;
    measureConnectedComponents(options: { mode: 'weak' }): {
      nodeIndices: Uint32Array;
      valuesByNode: Uint32Array;
      componentCount: number;
    };
    addEdges(edges: { from: number; to: number }[]): Uint32Array;
    defineNodeAttribute(name: string, type: number, dimension?: number): void;
    defineEdgeAttribute(name: string, type: number, dimension?: number): void;
    categorizeNodeAttribute(name: string, options: { sortOrder: 'frequency' }): void;
    getNodeAttributeNames(): string[];
    getNodeAttributeInfo(name: string): { type: number; dimension: number; complex: boolean } | null;
    getNodeAttributeCategoryDictionary(name: string): { entries: { id: number; label: string }[] };
    setNodeStringAttribute(name: string, index: number, value: string): void;
    getNodeStringAttribute(name: string, index: number): string | null;
    getNodeAttributeBuffer(name: string): { readonly view: Float32Array; bumpVersion?: () => void };
    getEdgeAttributeBuffer(name: string): { readonly view: Float32Array; bumpVersion?: () => void };
    withBufferAccess<T>(callback: () => T, options?: { nodeIndices?: boolean; edgeIndices?: boolean; edgesView?: boolean }): T;
    getOutNeighbors(index: number): { nodes: Uint32Array; edges: Uint32Array };
    saveBXNet(): Promise<Uint8Array>;
    saveNodeLinkJSON(options: { format: 'string' }): Promise<string>;
    dispose(): void;
  }
}
