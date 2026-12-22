import { copyFileSync, renameSync, rmSync } from "node:fs";
import { dirname, resolve } from "node:path";
import { fileURLToPath } from "node:url";

const here = dirname(fileURLToPath(import.meta.url));
const root = resolve(here, "../../..");
const landing = resolve(root, "landing");
const built = resolve(landing, "landing.html");
const index = resolve(landing, "index.html");

rmSync(index, { force: true });
renameSync(built, index);

copyFileSync(
  resolve(root, "release", "gearless-setup.exe"),
  resolve(landing, "gearless-setup.exe"),
);

for (const name of ["serve.cmd", "README.txt"]) {
  copyFileSync(
    resolve(here, "landing-files", name),
    resolve(landing, name),
  );
}

copyFileSync(
  resolve(here, "landing-files", "download-local.html"),
  resolve(landing, "download.html"),
);

copyFileSync(
  resolve(root, "app", "desktop", "public", "favicon.ico"),
  resolve(landing, "favicon.ico"),
);

console.log("Landing page ready: landing/index.html");
