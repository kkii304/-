import crypto from "node:crypto";
import fs from "node:fs/promises";
import path from "node:path";
import { Server } from "@hocuspocus/server";
import { applyUpdate, Doc, encodeStateAsUpdate } from "yjs";

const port = Number(process.env.COLLAB_PORT || 8090);
const address = process.env.COLLAB_ADDRESS || "127.0.0.1";
const secret = process.env.COLLAB_SECRET || "";
const dataDir = path.resolve(process.env.COLLAB_DATA_DIR || "../data/collab");

if (!secret) {
  throw new Error("COLLAB_SECRET is required");
}
await fs.mkdir(dataDir, { recursive: true });

function decodeBase64Url(value) {
  return Buffer.from(value.replace(/-/g, "+").replace(/_/g, "/"), "base64");
}

function verifyToken(token) {
  if (!token || !token.includes(".")) return null;
  const [payloadPart, signaturePart] = token.split(".", 2);
  const expected = crypto
    .createHmac("sha256", secret)
    .update(payloadPart)
    .digest();
  const received = decodeBase64Url(signaturePart);
  if (expected.length !== received.length || !crypto.timingSafeEqual(expected, received)) {
    return null;
  }
  const payload = JSON.parse(decodeBase64Url(payloadPart).toString("utf8"));
  if (!payload.exp || payload.exp < Math.floor(Date.now() / 1000)) return null;
  return payload;
}

function snapshotPath(documentName) {
  if (!/^[0-9a-f-]{36}$/i.test(documentName)) {
    throw new Error("Invalid document name");
  }
  return path.join(dataDir, `${documentName}.bin`);
}

const server = new Server({
  port,
  address,
  async onAuthenticate({ token, documentName }) {
    const payload = verifyToken(token);
    if (!payload || payload.page_id !== documentName) {
      throw new Error("Unauthorized collaboration document");
    }
    return {
      user: {
        id: payload.user_id,
        name: payload.email,
        canEdit: Boolean(payload.can_edit),
      },
    };
  },
  async beforeHandleMessage({ context, update }) {
    if (!context?.user?.canEdit && update?.length) {
      throw new Error("Current user has read-only access");
    }
  },
  async onLoadDocument({ documentName }) {
    try {
      const document = new Doc();
      applyUpdate(document, new Uint8Array(await fs.readFile(snapshotPath(documentName))));
      return document;
    } catch (error) {
      if (error.code === "ENOENT") return null;
      throw error;
    }
  },
  async onStoreDocument({ documentName, document }) {
    const update = Buffer.from(encodeStateAsUpdate(document));
    await fs.writeFile(snapshotPath(documentName), update);
  },
  debounce: 800,
  maxDebounce: 5000,
});

server.listen();
console.log(`Zhihui collaboration server listening on ws://127.0.0.1:${port}/collaboration`);
