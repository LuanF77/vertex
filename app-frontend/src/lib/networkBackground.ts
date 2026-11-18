import spaceBackground from '../assets/space-background.png';

export type NetworkBackground = 'default' | 'white';

export function createBackgroundImage(onLoad: () => void) {
  const image = new Image();
  image.onload = onLoad;
  image.src = spaceBackground;
  return image;
}

// The same canvas appears behind the network and is copied into the PNG.
export function paintNetworkBackground(canvas: HTMLCanvasElement, image: HTMLImageElement, mode: NetworkBackground) {
  const rect = canvas.getBoundingClientRect();
  canvas.width = Math.max(1, Math.round(rect.width));
  canvas.height = Math.max(1, Math.round(rect.height));
  const context = canvas.getContext('2d');
  if (!context) throw new Error('Não foi possível desenhar o fundo da rede.');
  const { width, height } = canvas;
  context.fillStyle = mode === 'white' ? '#ffffff' : '#050816';
  context.fillRect(0, 0, width, height);
  if (mode === 'white') return;

  const viewportWidth = document.documentElement.clientWidth;
  if (image.complete && image.naturalWidth) {
    const scale = Math.max(viewportWidth / image.naturalWidth, window.innerHeight / image.naturalHeight);
    const imageWidth = image.naturalWidth * scale;
    const imageHeight = image.naturalHeight * scale;
    context.filter = 'blur(18px)';
    context.drawImage(image, (viewportWidth - imageWidth) / 2 - rect.left,
      (window.innerHeight - imageHeight) / 2 - rect.top, imageWidth, imageHeight);
    context.filter = 'none';
  }

  const shade = context.createLinearGradient(0, -rect.top, 0, window.innerHeight - rect.top);
  shade.addColorStop(0, 'rgb(5 8 22 / 4%)');
  shade.addColorStop(1, 'rgb(5 8 22 / 12%)');
  context.fillStyle = shade;
  context.fillRect(0, 0, width, height);

  // Match the surrounding panel's gradients in panel coordinates, so the
  // default background continues smoothly across the viewport boundaries.
  const panel = canvas.closest('.network-panel')!.getBoundingClientRect();
  context.translate(panel.left - rect.left, panel.top - rect.top);
  const direction = [Math.sin(115 * Math.PI / 180), -Math.cos(115 * Math.PI / 180)];
  const length = panel.width * direction[0] + panel.height * direction[1];
  const tint = context.createLinearGradient(
    panel.width / 2 - direction[0] * length / 2, panel.height / 2 - direction[1] * length / 2,
    panel.width / 2 + direction[0] * length / 2, panel.height / 2 + direction[1] * length / 2,
  );
  tint.addColorStop(0, 'rgb(22 32 65 / 76%)');
  tint.addColorStop(1, 'rgb(15 34 55 / 76%)');
  context.fillStyle = tint;
  context.fillRect(0, 0, panel.width, panel.height);

  for (const [x, y, color] of [[.04, 0, 'rgb(63 115 207 / 20%)'], [1, 1, 'rgb(35 108 182 / 21%)']] as const) {
    context.save();
    context.translate(panel.width * x, panel.height * y);
    context.scale(panel.width * Math.max(x, 1 - x) * Math.SQRT2, panel.height * Math.max(y, 1 - y) * Math.SQRT2);
    const glow = context.createRadialGradient(0, 0, 0, 0, 0, 1);
    glow.addColorStop(0, color);
    glow.addColorStop(.5, 'transparent');
    context.fillStyle = glow;
    context.fillRect(-2, -2, 4, 4);
    context.restore();
  }
}

export function copyNetworkBackground(background: HTMLCanvasElement) {
  const copy = document.createElement('canvas');
  copy.width = background.width;
  copy.height = background.height;
  const context = copy.getContext('2d');
  if (!context) throw new Error('Não foi possível preparar o fundo da imagem.');
  context.drawImage(background, 0, 0);
  return copy;
}

export async function composeNetworkImage(background: HTMLCanvasElement, network: Blob) {
  const bitmap = await createImageBitmap(network);
  try {
    // Native export uses the logical viewport at supersampling 1.
    const output = document.createElement('canvas');
    output.width = bitmap.width;
    output.height = bitmap.height;
    const context = output.getContext('2d');
    if (!context) throw new Error('Não foi possível compor a imagem da rede.');
    context.drawImage(background, 0, 0, output.width, output.height);
    context.drawImage(bitmap, 0, 0);
    return await new Promise<Blob>((resolve, reject) => {
      output.toBlob((blob) => blob ? resolve(blob) : reject(new Error('Não foi possível gerar o PNG.')), 'image/png');
    });
  } finally {
    bitmap.close();
  }
}
