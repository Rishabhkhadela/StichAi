import { readFileSync, writeFileSync } from "node:fs";
import { stripTypeScriptTypes } from "node:module";
const root = new URL(
  "../../packages/embroidery-engine/src/stitchai_engine/",
  import.meta.url,
);
writeFileSync(
  new URL("simulator.js", root),
  stripTypeScriptTypes(
    readFileSync(new URL("simulator.ts", import.meta.url), "utf8"),
  ).replace(/[ \t]+$/gm, "").trimStart(),
);
