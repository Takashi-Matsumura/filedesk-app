import { crc32, inflateRawSync } from "node:zlib";

const bad = () => new Error("zip");

/** ZIP から、指定した部品だけを取り出す。見る人によって中身の解釈が分かれるファイル（同じ名前の部品が2つあるなど）は断る */
export function readParts(zip: Buffer, names: string[], limit: number): Map<string, Buffer> {
  let end = -1;
  for (let i = zip.length - 22; i >= Math.max(0, zip.length - 22 - 0xffff); i--)
    if (zip.readUInt32LE(i) === 0x06054b50 && i + 22 + zip.readUInt16LE(i + 20) === zip.length) {
      end = i;
      break;
    }
  if (end < 0) throw bad();
  const count = zip.readUInt16LE(end + 10);
  const start = zip.readUInt32LE(end + 16);
  if (count === 0xffff || start === 0xffffffff || count !== zip.readUInt16LE(end + 8) || start + zip.readUInt32LE(end + 12) !== end) throw bad();

  const found = new Map<string, Buffer>();
  const seen = new Set<string>();
  let at = start;
  for (let n = 0; n < count; n++) {
    if (at + 46 > end || zip.readUInt32LE(at) !== 0x02014b50) throw bad();
    const flags = zip.readUInt16LE(at + 8);
    const method = zip.readUInt16LE(at + 10);
    const crc = zip.readUInt32LE(at + 16);
    const packed = zip.readUInt32LE(at + 20);
    const size = zip.readUInt32LE(at + 24);
    const nameLength = zip.readUInt16LE(at + 28);
    const local = zip.readUInt32LE(at + 42);
    const name = zip.toString("utf8", at + 46, at + 46 + nameLength);
    const key = name.toLowerCase().replaceAll("\\", "/").replace(/^\/+/, "");
    if (seen.has(key)) throw bad();
    seen.add(key);
    at += 46 + nameLength + zip.readUInt16LE(at + 30) + zip.readUInt16LE(at + 32);
    const wanted = names.find((x) => x.toLowerCase() === key);
    if (!wanted) continue;
    if (flags & 1 || size > limit || zip.readUInt32LE(local) !== 0x04034b50) throw bad();
    const localName = zip.toString("utf8", local + 30, local + 30 + zip.readUInt16LE(local + 26));
    if (localName !== name) throw bad();
    const from = local + 30 + zip.readUInt16LE(local + 26) + zip.readUInt16LE(local + 28);
    if (from + packed > start) throw bad();
    const raw = zip.subarray(from, from + packed);
    const data = method === 0 ? raw : method === 8 ? inflateRawSync(raw, { maxOutputLength: limit }) : null;
    if (!data || data.length !== size || crc32(data) !== crc) throw bad();
    found.set(wanted, data);
  }
  if (!seen.has("[content_types].xml")) throw bad();
  return found;
}
