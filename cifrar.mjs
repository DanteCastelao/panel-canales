// node cifrar.mjs cifrar|abrir entrada salida   (clave en PANEL_CLAVE, 32 bytes en base64url)
import { readFileSync, writeFileSync } from 'node:fs'
const [modo, de, a] = process.argv.slice(2)
const k = await crypto.subtle.importKey('raw', Buffer.from(process.env.PANEL_CLAVE, 'base64url'), 'AES-GCM', false, ['encrypt', 'decrypt'])
const x = readFileSync(de)
if (modo === 'cifrar') {
  const iv = crypto.getRandomValues(new Uint8Array(12))
  writeFileSync(a, Buffer.concat([iv, Buffer.from(await crypto.subtle.encrypt({ name: 'AES-GCM', iv }, k, x))]))
} else writeFileSync(a, Buffer.from(await crypto.subtle.decrypt({ name: 'AES-GCM', iv: x.subarray(0, 12) }, k, x.subarray(12))))
