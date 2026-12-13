const ts = require("typescript"),
  fs = require("node:fs");
const source = fs.readFileSync("../simulator/playback.ts", "utf8");
const result = ts.transpileModule(source, {
  compilerOptions: {
    target: ts.ScriptTarget.ES2022,
    module: ts.ModuleKind.ES2022,
  },
  reportDiagnostics: true,
});
if (result.diagnostics.length) throw Error("Playback transpilation failed");
fs.writeFileSync("playback.js", result.outputText);
