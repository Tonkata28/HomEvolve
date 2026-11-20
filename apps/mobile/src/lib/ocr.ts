/**
 * Reads the text of a house book from a PDF or a photo, on the device itself.
 *
 * - A PDF that already contains text (printed from Excel/Word) is read directly with pdf.js:
 *   fast and exact, no recognition needed.
 * - A photo or a scanned PDF goes through Tesseract (OCR) for Bulgarian and English.
 *
 * Nothing is uploaded: the house book holds personal data (owners' names), so it stays on
 * the phone. Both libraries are loaded only when a file is chosen, keeping the app light.
 */

export type OcrProgress = { stage: 'reading' | 'recognizing'; percent: number };

export const MAX_FILE_BYTES = 10 * 1024 * 1024;

/** Below this many characters per page a PDF is treated as a scan and recognized instead. */
const MIN_TEXT_PER_PAGE = 40;

export async function readHouseBook(file: File, onProgress: (p: OcrProgress) => void): Promise<string> {
  if (file.type === 'application/pdf' || file.name.toLowerCase().endsWith('.pdf')) {
    return readPdf(file, onProgress);
  }
  return recognize([await prepareForOcr(file)], onProgress);
}

/**
 * Phone photos are often small, coloured and unevenly lit. OCR reads much better from a
 * large, grey, high-contrast picture, so the photo is redrawn that way first.
 */
async function prepareForOcr(file: File): Promise<HTMLCanvasElement> {
  const bitmap = await createImageBitmap(file);
  // Text needs about 2000 px across to be read reliably; very large photos are reduced.
  const scale = Math.min(3000 / bitmap.width, Math.max(1, 2000 / bitmap.width));
  const canvas = document.createElement('canvas');
  canvas.width = Math.round(bitmap.width * scale);
  canvas.height = Math.round(bitmap.height * scale);
  const context = canvas.getContext('2d', { willReadFrequently: true })!;
  context.filter = 'grayscale(1) contrast(1.6) brightness(1.08)';
  context.drawImage(bitmap, 0, 0, canvas.width, canvas.height);
  bitmap.close();
  return canvas;
}

async function readPdf(file: File, onProgress: (p: OcrProgress) => void): Promise<string> {
  const pdfjs = await import('pdfjs-dist');
  const worker = await import('pdfjs-dist/build/pdf.worker.min.mjs?url');
  pdfjs.GlobalWorkerOptions.workerSrc = worker.default;

  const pdf = await pdfjs.getDocument({ data: await file.arrayBuffer() }).promise;
  const pages: string[] = [];
  const scans: HTMLCanvasElement[] = [];

  for (let number = 1; number <= pdf.numPages; number += 1) {
    onProgress({ stage: 'reading', percent: Math.round((number / pdf.numPages) * 100) });
    const page = await pdf.getPage(number);
    const content = await page.getTextContent();
    const text = linesFromPdfItems(content.items as PdfTextItem[]);
    if (text.replace(/\s/g, '').length >= MIN_TEXT_PER_PAGE) {
      pages.push(text);
    } else {
      // No text layer: draw the page as a picture and recognize it.
      const viewport = page.getViewport({ scale: 2 });
      const canvas = document.createElement('canvas');
      canvas.width = viewport.width;
      canvas.height = viewport.height;
      await page.render({ canvasContext: canvas.getContext('2d')!, viewport }).promise;
      scans.push(canvas);
    }
  }

  if (scans.length > 0) pages.push(await recognize(scans, onProgress));
  return pages.join('\n');
}

interface PdfTextItem {
  str: string;
  transform: number[];
}

/** pdf.js returns separate pieces of text with positions; pieces on the same height form a line. */
function linesFromPdfItems(items: PdfTextItem[]): string {
  const rows = new Map<number, { x: number; text: string }[]>();
  for (const item of items) {
    if (!item.str.trim()) continue;
    const y = Math.round(item.transform[5]! / 3) * 3; // tolerate tiny differences in height
    const row = rows.get(y) ?? [];
    row.push({ x: item.transform[4]!, text: item.str });
    rows.set(y, row);
  }
  return [...rows.entries()]
    .sort((a, b) => b[0] - a[0]) // PDF y grows upwards: top of the page first
    .map(([, row]) =>
      row
        .sort((a, b) => a.x - b.x)
        .map((piece) => piece.text.trim())
        .join('  '),
    )
    .join('\n');
}

async function recognize(images: (File | HTMLCanvasElement)[], onProgress: (p: OcrProgress) => void): Promise<string> {
  const { createWorker } = await import('tesseract.js');
  let done = 0;
  // Everything comes from the app itself (vite.config.ts copies it), never from a CDN.
  const base = `${import.meta.env.BASE_URL}ocr`;
  const worker = await createWorker(['bul', 'eng'], undefined, {
    workerPath: `${base}/worker.min.js`,
    corePath: base,
    langPath: `${base}/lang`,
    gzip: false,
    logger: (message) => {
      if (message.status === 'recognizing text') {
        const percent = ((done + message.progress) / images.length) * 100;
        onProgress({ stage: 'recognizing', percent: Math.round(percent) });
      }
    },
  });
  try {
    const texts: string[] = [];
    for (const image of images) {
      const result = await worker.recognize(image);
      texts.push(result.data.text);
      done += 1;
    }
    return texts.join('\n');
  } finally {
    await worker.terminate();
  }
}
