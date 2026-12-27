// The backend's messages (launcher/backend/wire.py), without a page.

/** A message of the backend: its JSON object, or { t: 'data', scene, name, at, size, bytes }. Null: neither. */
export function readMessage(buffer) {
  const bytes = buffer instanceof Uint8Array ? buffer : new Uint8Array(buffer);
  const json = (b) => JSON.parse(new TextDecoder().decode(b));
  try {
    if (bytes[0] === 74) return json(bytes.subarray(1));        // J
    if (bytes[0] !== 66) return null;                           // B
    const n = new DataView(bytes.buffer, bytes.byteOffset + 1, 4).getUint32(0, true);
    return { ...json(bytes.subarray(5, 5 + n)), t: 'data', bytes: bytes.subarray(5 + n) };
  } catch {
    return null;
  }
}

/** Puts the pieces of the scene's data together. add() returns the whole when its last piece came, else null. */
export class Pieces {
  parts = new Map();

  add({ name, at, size, bytes }) {
    if (at === 0 && bytes.length === size) return bytes;
    let p = this.parts.get(name);
    if (!p) this.parts.set(name, p = { whole: new Uint8Array(size), got: 0 });
    p.whole.set(bytes, at);
    p.got += bytes.length;
    if (p.got < size) return null;
    this.parts.delete(name);
    return p.whole;
  }
}
