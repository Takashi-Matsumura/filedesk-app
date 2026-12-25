const TABLE = Uint32Array.from({ length: 256 }, (_, n) => {
  for (let k = 0; k < 8; k++) n = n & 1 ? 0xedb88320 ^ (n >>> 1) : n >>> 1;
  return n;
});
function crc32(data: Uint8Array) {
  let c = 0xffffffff;
  for (const b of data) c = TABLE[(c ^ b) & 255] ^ (c >>> 8);
  return (c ^ 0xffffffff) >>> 0;
}

/** ファイルを1つの ZIP にする。Excel などは元から圧縮されているので、縮めずに入れる */
export function zip(files: { name: string; data: Uint8Array<ArrayBuffer> }[], now = new Date()): Blob {
  const date = ((Math.max(1980, now.getFullYear()) - 1980) << 9) | ((now.getMonth() + 1) << 5) | now.getDate();
  const time = (now.getHours() << 11) | (now.getMinutes() << 5) | (now.getSeconds() >> 1);
  const body: Uint8Array<ArrayBuffer>[] = [];
  const list: Uint8Array<ArrayBuffer>[] = [];
  let at = 0;
  for (const { name, data } of files) {
    const n = new TextEncoder().encode(name);
    // どちらの見出しにも共通の部分。0x800 は、名前が UTF-8 であること
    const common = new DataView(new ArrayBuffer(26));
    [20, 0x800, 0, time, date].forEach((v, i) => common.setUint16(i * 2, v, true));
    [crc32(data), data.length, data.length].forEach((v, i) => common.setUint32(10 + i * 4, v, true));
    common.setUint16(22, n.length, true);
    const local = new Uint8Array(30 + n.length);
    local.set([0x50, 0x4b, 3, 4]);
    local.set(new Uint8Array(common.buffer), 4);
    local.set(n, 30);
    const entry = new Uint8Array(46 + n.length);
    entry.set([0x50, 0x4b, 1, 2, 20, 0]);
    entry.set(new Uint8Array(common.buffer), 6);
    new DataView(entry.buffer).setUint32(42, at, true);
    entry.set(n, 46);
    body.push(local, data);
    list.push(entry);
    at += local.length + data.length;
  }
  const end = new DataView(new ArrayBuffer(22));
  end.setUint32(0, 0x06054b50, true);
  end.setUint16(8, files.length, true);
  end.setUint16(10, files.length, true);
  end.setUint32(
    12,
    list.reduce((t, e) => t + e.length, 0),
    true,
  );
  end.setUint32(16, at, true);
  return new Blob([...body, ...list, end], { type: "application/zip" });
}
