import type {
  DocumentKind,
  RetrievalChunk,
  WorkspaceDocument,
  WorkspaceSource,
} from "@/lib/types";

export function getExtension(fileName: string) {
  return fileName.split(".").pop()?.toLowerCase() ?? "";
}

export function categorizeFile(fileName: string, mimeType: string) {
  const extension = getExtension(fileName);

  if (extension === "pdf" || mimeType === "application/pdf") {
    return "pdf" as const;
  }

  if (extension === "csv" || mimeType.includes("csv")) {
    return "csv" as const;
  }

  if (
    ["png", "jpg", "jpeg", "webp", "gif"].includes(extension) ||
    mimeType.startsWith("image/")
  ) {
    return "image" as const;
  }

  return "text" as const;
}

export function parseCsv(text: string) {
  const rows: string[][] = [];
  let row: string[] = [];
  let value = "";
  let inQuotes = false;

  for (let index = 0; index < text.length; index += 1) {
    const character = text[index];
    const next = text[index + 1];

    if (character === '"') {
      if (inQuotes && next === '"') {
        value += '"';
        index += 1;
      } else {
        inQuotes = !inQuotes;
      }
      continue;
    }

    if (character === "," && !inQuotes) {
      row.push(value.trim());
      value = "";
      continue;
    }

    if ((character === "\n" || character === "\r") && !inQuotes) {
      if (character === "\r" && next === "\n") {
        index += 1;
      }
      row.push(value.trim());
      if (row.some((cell) => cell.length > 0)) {
        rows.push(row);
      }
      row = [];
      value = "";
      continue;
    }

    value += character;
  }

  if (value.length || row.length) {
    row.push(value.trim());
    if (row.some((cell) => cell.length > 0)) {
      rows.push(row);
    }
  }

  const headers = rows.shift() ?? [];
  return { headers, rows };
}

export function buildCsvSources(
  documentId: string,
  fileName: string,
  parsed: { headers: string[]; rows: string[][] },
  splitSources: boolean,
  chunkSize: number,
): WorkspaceSource[] {
  if (!splitSources) {
    return [
      {
        id: `${documentId}-csv-1`,
        documentId,
        title: `${fileName} overview`,
        text: summarizeCsv(parsed),
        type: "csv" as const,
        source: fileName,
      },
    ];
  }

  const rowsPerChunk = Math.max(4, Math.floor(chunkSize / 130));
  const chunks: WorkspaceSource[] = [];

  for (let index = 0; index < parsed.rows.length; index += rowsPerChunk) {
    const slice = parsed.rows.slice(index, index + rowsPerChunk);
    const chunkText = slice
      .map((row, rowIndex) => {
        const pairs = parsed.headers.map(
          (header, cellIndex) => `${header}: ${row[cellIndex] || ""}`,
        );
        return `Row ${index + rowIndex + 1}: ${pairs.join(" | ")}`;
      })
      .join("\n");

    chunks.push({
      id: `${documentId}-csv-${index}`,
      documentId,
      title: `${fileName} rows ${index + 1}-${index + slice.length}`,
      text: chunkText,
      type: "csv",
      source: fileName,
      table: {
        headers: parsed.headers,
        rows: slice,
      },
    });
  }

  return chunks.length
    ? chunks
    : [
        {
          id: `${documentId}-csv-empty`,
          documentId,
          title: `${fileName} overview`,
          text: "The CSV is empty.",
          type: "csv",
          source: fileName,
        },
      ];
}

export function buildTextSources(
  documentId: string,
  fileName: string,
  text: string,
  splitSources: boolean,
  chunkSize: number,
): WorkspaceSource[] {
  const cleanText = text.replace(/\r/g, "").trim();

  if (!cleanText) {
    return [
      {
        id: `${documentId}-text-empty`,
        documentId,
        title: `${fileName} summary`,
        text: "This file is empty.",
        type: "text" as const,
        source: fileName,
      },
    ];
  }

  if (!splitSources) {
    return [
      {
        id: `${documentId}-text-1`,
        documentId,
        title: `${fileName} overview`,
        text: cleanText,
        type: "text" as const,
        source: fileName,
      },
    ];
  }

  const chunks: WorkspaceSource[] = [];
  let chunkIndex = 1;

  for (const piece of chunkLongText(cleanText, chunkSize)) {
    chunks.push({
      id: `${documentId}-text-${chunkIndex}`,
      documentId,
      title: `${fileName} chunk ${chunkIndex}`,
      text: piece,
      type: "text",
      source: fileName,
    });
    chunkIndex += 1;
  }

  return chunks;
}

export function buildImageSources(
  documentId: string,
  fileName: string,
  fileMeta: { type: string; size: number },
  dimensions: { width: number; height: number },
  splitSources: boolean,
): WorkspaceSource[] {
  const metadataText = [
    `File name: ${fileName}`,
    `Format: ${fileMeta.type || "Unknown image type"}`,
    `Dimensions: ${dimensions.width} x ${dimensions.height}`,
    `Size: ${formatBytes(fileMeta.size)}`,
  ].join("\n");

  if (!splitSources) {
    return [
      {
        id: `${documentId}-image-1`,
        documentId,
        title: `${fileName} overview`,
        text: `${metadataText}\n\nConnect OCR or multimodal retrieval later to enrich this image source.`,
        type: "image" as const,
        source: fileName,
      },
    ];
  }

  return [
    {
      id: `${documentId}-image-meta`,
      documentId,
      title: `${fileName} metadata`,
      text: metadataText,
      type: "image",
      source: fileName,
    },
    {
      id: `${documentId}-image-note`,
      documentId,
      title: `${fileName} extraction note`,
      text: "This image is ready for preview now. Add OCR, captioning, or multimodal embeddings in the backend later.",
      type: "image",
      source: fileName,
    },
  ];
}

export function buildPdfSources(
  documentId: string,
  fileName: string,
  fileMeta: { type: string; size: number },
  splitSources: boolean,
): WorkspaceSource[] {
  const summary = [
    `File name: ${fileName}`,
    `MIME type: ${fileMeta.type || "application/pdf"}`,
    `Size: ${formatBytes(fileMeta.size)}`,
    "PDF preview is available. Connect page extraction in the backend when the real RAG pipeline is ready.",
  ].join("\n");

  if (!splitSources) {
    return [
      {
        id: `${documentId}-pdf-1`,
        documentId,
        title: `${fileName} overview`,
        text: summary,
        type: "pdf" as const,
        source: fileName,
      },
    ];
  }

  return [
    {
      id: `${documentId}-pdf-meta`,
      documentId,
      title: `${fileName} metadata`,
      text: summary,
      type: "pdf",
      source: fileName,
    },
    {
      id: `${documentId}-pdf-note`,
      documentId,
      title: `${fileName} extraction handoff`,
      text: "Best next step: have your backend split this PDF into semantic chunks or per-page sources with citations.",
      type: "pdf",
      source: fileName,
    },
  ];
}

export function getDocumentSources(
  document: WorkspaceDocument,
  splitSources: boolean,
  chunkSize: number,
): WorkspaceSource[] {
  if (document.typeLabel === "csv" && document.raw.headers && document.raw.rows) {
    return buildCsvSources(
      document.id,
      document.fileName,
      {
        headers: document.raw.headers,
        rows: document.raw.rows,
      },
      splitSources,
      chunkSize,
    );
  }

  if (document.typeLabel === "text" && document.raw.text) {
    return buildTextSources(
      document.id,
      document.fileName,
      document.raw.text,
      splitSources,
      chunkSize,
    );
  }

  if (document.typeLabel === "image" && document.raw.dimensions) {
    return buildImageSources(
      document.id,
      document.fileName,
      {
        type: document.mimeType,
        size: document.size,
      },
      document.raw.dimensions,
      splitSources,
    );
  }

  if (document.typeLabel === "pdf") {
    return buildPdfSources(
      document.id,
      document.fileName,
      {
        type: document.mimeType,
        size: document.size,
      },
      splitSources,
    );
  }

  return [];
}

export function buildRetrievalsFromSources(
  query: string,
  sources: WorkspaceSource[],
  selectedSourceId?: string | null,
) {
  const tokens = tokenize(query);

  const ranked = sources
    .map((source) => {
      const haystack = `${source.title} ${source.text} ${source.source}`.toLowerCase();
      let score = 0;

      for (const token of tokens) {
        if (haystack.includes(token)) {
          score += token.length;
        }
      }

      if (selectedSourceId && source.id === selectedSourceId) {
        score += 5;
      }

      return { source, score };
    })
    .filter((item) => item.score > 0)
    .sort((left, right) => right.score - left.score)
    .slice(0, 4);

  return ranked.map<RetrievalChunk>(({ source, score }) => ({
    id: source.id,
    title: source.title,
    source: source.source,
    snippet: clipText(source.text, 220),
    score: Math.min(1, score / Math.max(8, tokens.length * 8)),
  }));
}

export function buildUploadedAnswer(
  query: string,
  retrievals: RetrievalChunk[],
  documents: Pick<WorkspaceDocument, "fileName" | "typeLabel">[],
) {
  if (!retrievals.length) {
    const documentList = documents
      .slice(0, 4)
      .map((item) => `${item.fileName} (${item.typeLabel})`)
      .join(", ");

    return [
      `I could not find a strong lexical match for "${query}" in the uploaded sources.`,
      documentList
        ? `Current library: ${documentList}.`
        : "There are no uploaded documents in the workspace yet.",
      "This is still the local mock retrieval layer, so richer answers will come once the real backend retriever is connected.",
    ].join(" ");
  }

  const evidence = retrievals
    .map((item) => `- ${item.title}: ${item.snippet}`)
    .join("\n");

  return [
    "Here is the strongest local read from the uploaded SlotHub workspace:",
    evidence,
    "",
    "These source cards are acting as a NotebookLM-style grounding layer until your backend RAG system takes over.",
  ].join("\n");
}

export function countWords(text: string) {
  return text.trim().split(/\s+/).filter(Boolean).length;
}

export function clipText(text: string, maxLength: number) {
  const safeText = String(text).replace(/\s+/g, " ").trim();
  if (safeText.length <= maxLength) {
    return safeText;
  }
  return `${safeText.slice(0, maxLength).trim()}...`;
}

export function formatBytes(bytes: number) {
  if (!Number.isFinite(bytes)) {
    return "0 B";
  }

  const units = ["B", "KB", "MB", "GB"];
  let size = bytes;
  let unitIndex = 0;

  while (size >= 1024 && unitIndex < units.length - 1) {
    size /= 1024;
    unitIndex += 1;
  }

  return `${size.toFixed(size >= 10 || unitIndex === 0 ? 0 : 1)} ${units[unitIndex]}`;
}

function summarizeCsv(parsed: { headers: string[]; rows: string[][] }) {
  const sample = parsed.rows
    .slice(0, 5)
    .map((row, index) => {
      const line = parsed.headers
        .map((header, cellIndex) => `${header}: ${row[cellIndex] || ""}`)
        .join(" | ");
      return `Row ${index + 1}: ${line}`;
    })
    .join("\n");

  return [
    `Columns: ${parsed.headers.join(", ") || "Unknown"}`,
    `Rows: ${parsed.rows.length}`,
    sample ? `Sample:\n${sample}` : "Sample: no rows available",
  ].join("\n");
}

function tokenize(value: string) {
  return value
    .toLowerCase()
    .replace(/[^a-z0-9\s]/g, " ")
    .split(/\s+/)
    .filter(Boolean);
}

function chunkLongText(text: string, size: number) {
  const pieces: string[] = [];
  let start = 0;

  while (start < text.length) {
    let end = Math.min(start + size, text.length);

    if (end < text.length) {
      const breakpoint = text.lastIndexOf(" ", end);
      if (breakpoint > start + 120) {
        end = breakpoint;
      }
    }

    pieces.push(text.slice(start, end).trim());
    start = end;
  }

  return pieces.filter(Boolean);
}
