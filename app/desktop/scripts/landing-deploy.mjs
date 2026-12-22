import {
  copyFileSync,
  mkdirSync,
  readFileSync,
  rmSync,
  writeFileSync,
} from "node:fs";
import { dirname, resolve } from "node:path";
import { fileURLToPath } from "node:url";

const here = dirname(fileURLToPath(import.meta.url));
const root = resolve(here, "../../..");
const deploy = resolve(root, "landing-deploy");
const installer = resolve(root, "release", "gearless-setup.exe");
const partSize = 20 * 1024 * 1024;

rmSync(deploy, { recursive: true, force: true });
mkdirSync(resolve(deploy, "parts"), { recursive: true });

copyFileSync(resolve(root, "landing", "index.html"), resolve(deploy, "index.html"));
copyFileSync(resolve(root, "landing", "favicon.ico"), resolve(deploy, "favicon.ico"));

writeFileSync(
  resolve(deploy, "_headers"),
  `/*
  X-Content-Type-Options: nosniff
  X-Frame-Options: DENY
  Referrer-Policy: strict-origin-when-cross-origin
  Permissions-Policy: camera=(), microphone=(), geolocation=()
`,
);

const data = readFileSync(installer);
const parts = [];
for (let offset = 0, index = 1; offset < data.length; offset += partSize, index += 1) {
  const name = `gearless-setup.exe.part${index}`;
  const target = resolve(deploy, "parts", name);
  writeFileSync(target, data.subarray(offset, offset + partSize));
  parts.push(`./parts/${name}`);
}

const template = readFileSync(
  resolve(here, "landing-files", "download-cloud.html"),
  "utf8",
);
writeFileSync(
  resolve(deploy, "download.html"),
  template
    .replace("__PARTS__", JSON.stringify(parts))
    .replace("__TOTAL__", String(data.length)),
);

console.log(
  `Cloudflare deploy folder ready: landing-deploy (${parts.length} installer parts)`,
);
