import { createPrivateKey, sign, type KeyObject } from "node:crypto";

export function base64url(input: Buffer | string): string {
  return Buffer.from(input).toString("base64url");
}

/** Sign a compact JWT with RS256 (Google) or ES256 (Apple). */
export function signJwt(
  header: Record<string, unknown>,
  payload: Record<string, unknown>,
  key: string | KeyObject,
): string {
  const keyObject = typeof key === "string" ? createPrivateKey(key) : key;
  const alg = header.alg;
  const input = `${base64url(JSON.stringify(header))}.${base64url(JSON.stringify(payload))}`;
  let signature: Buffer;
  if (alg === "RS256") {
    signature = sign("sha256", Buffer.from(input), keyObject);
  } else if (alg === "ES256") {
    signature = sign("sha256", Buffer.from(input), { key: keyObject, dsaEncoding: "ieee-p1363" });
  } else {
    throw new Error(`Unsupported JWT alg: ${String(alg)}`);
  }
  return `${input}.${base64url(signature)}`;
}

export function nowSeconds(): number {
  return Math.floor(Date.now() / 1000);
}
