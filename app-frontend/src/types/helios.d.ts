import 'helios-web';

declare module 'helios-web' {
  interface Helios {
    // Public lifecycle method missing from the package's declaration file.
    destroy(): void;
    enableNodePicking(options?: { hoverEnabled?: boolean }): this;
    exportFigureBlob(options: {
      format: 'png';
      supersampling: number;
      includeLabels: boolean;
      includeLegends: boolean;
      includeInterface: boolean;
      transparentBackground: boolean;
    }): Promise<Blob>;
  }
}
