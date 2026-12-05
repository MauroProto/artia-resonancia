const textEncoder = new TextEncoder();
const localHeaderBytes = 30;
const directoryHeaderBytes = 46;
const archiveEndBytes = 22;

const crcTable = Uint32Array.from({length: 256}, (_, byte) => {
  let crc = byte;
  for (let bit = 0; bit < 8; bit++) {
    crc = (crc >>> 1) ^ ((crc & 1) ? 0xedb88320 : 0);
  }
  return crc;
});

function crc32(bytes) {
  let crc = 0xffffffff;
  for (const byte of bytes) crc = (crc >>> 8) ^ crcTable[(crc ^ byte) & 0xff];
  return (crc ^ 0xffffffff) >>> 0;
}

function supportsRawDeflate() {
  try {
    new CompressionStream("deflate-raw");
    return true;
  } catch {
    return false;
  }
}

function zipHeader(length, signature) {
  const view = new DataView(new ArrayBuffer(length));
  view.setUint32(0, signature, true);
  return view;
}

function writeEntry(header, start, entry, nameLength) {
  header.setUint16(start, 20, true); // ZIP version 2.0
  header.setUint16(start + 4, entry.method, true);
  header.setUint16(start + 8, 0x0021, true); // DOS date 1980-01-01
  header.setUint32(start + 10, entry.crc, true);
  header.setUint32(start + 14, entry.data.size, true);
  header.setUint32(start + 18, entry.size, true);
  header.setUint16(start + 22, nameLength, true);
}

export async function packDicomStudy(files, archiveLimit) {
  const canCompress = supportsRawDeflate();
  const entries = [];
  let archiveBytes = archiveEndBytes;
  for (const file of files) {
    const bytes = new Uint8Array(await file.arrayBuffer());
    if (bytes[128] !== 68 || bytes[129] !== 73 || bytes[130] !== 67 || bytes[131] !== 77) {
      throw new Error("Seleccioná imágenes DICOM de la resonancia. Artia no pudo leer uno de los archivos.");
    }
    const original = new Blob([bytes]);
    let data = original;
    let method = 0;
    if (canCompress) {
      const compressed = await new Response(original.stream().pipeThrough(new CompressionStream("deflate-raw"))).blob();
      if (compressed.size < original.size) {
        data = compressed;
        method = 8;
      }
    }
    const hash = new Uint8Array(await crypto.subtle.digest("SHA-256", bytes));
    const key = Array.from(hash, (byte) => byte.toString(16).padStart(2, "0")).join("");
    entries.push({size: original.size, crc: crc32(bytes), method, key, data});
    // Every generated entry name is 14 ASCII bytes: "corte-0001.dcm".
    archiveBytes += localHeaderBytes + directoryHeaderBytes + 28 + data.size;
    if (archiveBytes > archiveLimit) {
      throw new Error("El estudio supera el límite de carga. Seleccioná las series que querés analizar.");
    }
  }

  // Stable ordering gives the same archive for the same selection in any order.
  entries.sort((left, right) => left.key.localeCompare(right.key));
  const body = [];
  const directory = [];
  let offset = 0;
  let directoryBytes = 0;
  for (const [index, entry] of entries.entries()) {
    const name = textEncoder.encode(`corte-${String(index + 1).padStart(4, "0")}.dcm`);
    const local = zipHeader(localHeaderBytes, 0x04034b50);
    writeEntry(local, 4, entry, name.length);
    body.push(local.buffer, name, entry.data);

    const central = zipHeader(directoryHeaderBytes, 0x02014b50);
    central.setUint16(4, 20, true);
    writeEntry(central, 6, entry, name.length);
    central.setUint32(42, offset, true);
    directory.push(central.buffer, name);
    directoryBytes += directoryHeaderBytes + name.length;
    offset += localHeaderBytes + name.length + entry.data.size;
  }

  const end = zipHeader(archiveEndBytes, 0x06054b50);
  end.setUint16(8, entries.length, true);
  end.setUint16(10, entries.length, true);
  end.setUint32(12, directoryBytes, true);
  end.setUint32(16, offset, true);
  return new File([...body, ...directory, end.buffer], "estudio-dicom.zip", {type: "application/zip"});
}
