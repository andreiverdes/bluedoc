// Builds bluedoc's HorizonUI vendor from a HorizonUI checkout (see build_vendor.sh, which runs this with node):
//   horizon-ui.js   @horizonloop/ui as one minified IIFE: window.HorizonUI
//   horizon-ui.css  HorizonUI's stylesheet, built by the checkout's Tailwind CLI, minified
// React and ReactDOM are never bundled twice: imports of react, react-dom and react-dom/client read the window globals
// react.js sets. react/jsx-runtime is React's own production build (it only makes element objects). Licence comments go
// to the end of the bundle; the bundled packages, their versions and licences are listed in THIRD_PARTY_NOTICES.md,
// generated here from the build's inputs.
// The same checkout gives byte-identical files: no dates, temp paths or absolute paths reach the output.
import { execFileSync } from "node:child_process";
import { copyFileSync, existsSync, mkdirSync, mkdtempSync, readFileSync, readdirSync, rmSync, writeFileSync } from "node:fs";
import { createRequire } from "node:module";
import { tmpdir } from "node:os";
import { dirname, join, resolve } from "node:path";
import { fileURLToPath } from "node:url";

const [checkoutArg, outArg] = process.argv.slice(2);
if (!checkoutArg || !outArg) {
  console.error("usage: node tools/build_vendor.mjs <horizon-ui checkout> <vendor dir>");
  process.exit(2);
}
const HERE = dirname(fileURLToPath(import.meta.url));
const HZ = resolve(checkoutArg), OUT = resolve(outArg);
const pkgJson = dir => JSON.parse(readFileSync(join(dir, "package.json"), "utf8"));
const ui = pkgJson(HZ);
if (ui.name !== "@horizonloop/ui") {
  console.error(`${HZ} is not a HorizonUI checkout (want @horizonloop/ui)`);
  process.exit(2);
}
const esbuild = createRequire(join(HZ, "package.json"))("esbuild");

// the window globals react.js and horizon-ui.js set, as CommonJS modules so named imports and require() both work
const GLOBALS = { "react": "React", "react-dom": "ReactDOM", "react-dom/client": "ReactDOM" };
const globalsPlugin = names => ({
  name: "window-globals",
  setup(b) {
    const filter = new RegExp(`^(${Object.keys(names).map(n => n.replace(/[/.]/g, "\\$&")).join("|")})$`);
    b.onResolve({ filter }, a => ({ path: a.path, namespace: "window-global" }));
    b.onLoad({ filter: /.*/, namespace: "window-global" }, a => ({ contents: `module.exports = window.${names[a.path]};`, loader: "js" }));
  },
});

const bundle = async (entry, globals) => {
  const r = await esbuild.build({
    stdin: { contents: entry, resolveDir: HZ, sourcefile: "bluedoc-entry.js", loader: "js" },
    absWorkingDir: HZ,               // paths in the licence notes stay relative to the checkout
    bundle: true, write: false, metafile: true,
    format: "iife", platform: "browser", target: "es2022", charset: "utf8",
    minify: true, legalComments: "eof",
    define: { "process.env.NODE_ENV": '"production"' },
    jsx: "automatic",
    plugins: [globalsPlugin(globals)],
    logLevel: "warning",
  });
  // the files that reached the output (the metafile's inputs also list files tree-shaking dropped)
  const [out] = Object.values(r.metafile.outputs);
  return { code: r.outputFiles[0].text, inputs: Object.entries(out.inputs).filter(([, i]) => i.bytesInOutput > 0).map(([f]) => f), sizes: out.inputs };
};

// the npm package an input file belongs to (the innermost node_modules entry), or null for HorizonUI's own sources
const owner = file => {
  const parts = file.split("/"), i = parts.lastIndexOf("node_modules");
  if (i < 0) return null;
  const name = parts[i + 1].startsWith("@") ? `${parts[i + 1]}/${parts[i + 2]}` : parts[i + 1];
  return { name, dir: join(HZ, ...parts.slice(0, i + 1), name) };
};
const packagesOf = inputs => {
  const seen = new Map();
  for (const f of inputs) {
    const o = owner(f);
    if (o && !seen.has(o.name)) {
      const p = pkgJson(o.dir);
      seen.set(o.name, { name: o.name, version: p.version, license: p.license, dir: o.dir });
    }
  }
  return [...seen.values()].sort((a, b) => (a.name < b.name ? -1 : a.name > b.name ? 1 : 0));
};
const mustNotBundle = (what, inputs) => {
  const bad = inputs.filter(f => /node_modules\/(react-dom|scheduler)\//.test(f) || /node_modules\/react\/(?!jsx-runtime\.js|cjs\/react-jsx-runtime\.production\.js)/.test(f));
  if (bad.length) throw new Error(`${what} bundles a second copy of: ${bad.slice(0, 5).join(", ")}`);
};

const work = mkdtempSync(join(tmpdir(), "bluedoc-vendor-"));
try {
  const familyList = pkgs => {
    const fam = new Set(pkgs.map(p => (p.name.startsWith("@radix-ui/") ? "@radix-ui/*" : p.name.startsWith("@floating-ui/") ? "@floating-ui/*" : p.name)));
    return [...fam].join(", ");
  };

  // horizon-ui.js
  const hz = await bundle(`import * as HorizonUI from "./src/index.ts";\nwindow.HorizonUI = HorizonUI;\n`, GLOBALS);
  mustNotBundle("horizon-ui.js", hz.inputs);
  const hzPkgs = packagesOf(hz.inputs);
  const hzCode = `/*! ${ui.name} ${ui.version} (${ui.license}, HorizonLoop SRL): bluedoc browser bundle, window.HorizonUI; React and ReactDOM from `
    + `react.js. Bundled: ${familyList(hzPkgs)} (THIRD_PARTY_NOTICES.md, licences in licenses/). */\n${hz.code}`;

  // horizon-ui.css: the package's own `npm run css`, minified, written outside the checkout
  const css = join(work, "horizon-ui.css");
  execFileSync(join(HZ, "node_modules/.bin/tailwindcss"), ["-i", "src/styles/index.css", "-o", css, "--minify"], { cwd: HZ, stdio: ["ignore", "ignore", "pipe"] });

  // licences: HorizonUI's own files as they ship, plus the texts of bundled packages HorizonUI's licenses/ lacks
  const COVERED = { "react": "react-MIT.txt", "radix-ui": "radix-ui-MIT.txt", "@radix-ui/": "radix-ui-MIT.txt", "@floating-ui/": "floating-ui-MIT.txt",
    "lucide-react": "lucide-react-ISC-MIT.txt", "clsx": "clsx-MIT.txt", "tailwind-merge": "tailwind-merge-MIT.txt" };
  const coveredBy = name => Object.entries(COVERED).find(([k]) => (k.endsWith("/") ? name.startsWith(k) : name === k))?.[1];
  const licFiles = new Map(readdirSync(join(HZ, "licenses")).map(f => [f, readFileSync(join(HZ, "licenses", f))]));
  const missing = [];
  const licenceFile = p => {
    const have = coveredBy(p.name);
    if (have) return have;
    const name = `${p.name.replace(/^@/, "").replace(/\//g, "-")}-${String(p.license).replace(/[^A-Za-z0-9.-]+/g, "-")}.txt`;
    const src = readdirSync(p.dir).find(f => /^(licen[cs]e|copying)(\.(md|txt))?$/i.test(f));
    // a package that ships no licence file: its text from its repository, kept in tools/vendor-licenses/
    const file = src ? join(p.dir, src) : join(HERE, "vendor-licenses", name);
    if (!existsSync(file)) { missing.push(`${p.name} ${p.version} (${p.license}, ${JSON.stringify(pkgJson(p.dir).repository)}): save it as tools/vendor-licenses/${name}`); return name; }
    licFiles.set(name, readFileSync(file));
    return name;
  };
  const list = pkgs => pkgs.map(p => `- \`${p.name}\` ${p.version} (${p.license}): \`licenses/${licenceFile(p)}\``).join("\n");
  const notices = readFileSync(join(HZ, "THIRD_PARTY_NOTICES.md"), "utf8").trimEnd() + `

## bluedoc's browser bundles

bluedoc ships HorizonUI as browser scripts built by bluedoc's \`tools/build_vendor.sh\` from the ${ui.name} ${ui.version} sources,
with esbuild ${esbuild.version}. Each script ends with the licence comments of the code it bundles. React and ReactDOM come
from \`react.js\` (React's own production builds, MIT, \`licenses/react-MIT.txt\`); \`react/jsx-runtime\` is bundled from React.

### horizon-ui.js (${ui.name} ${ui.version}, ${ui.license})

${list(hzPkgs)}

### horizon-ui.css

Built with \`tailwindcss\` and \`@tailwindcss/cli\` (MIT, \`licenses/tailwindcss-MIT.txt\`); it embeds the Inter and JetBrains Mono
fonts (SIL Open Font License 1.1, \`licenses/Inter-OFL-1.1.txt\` and \`licenses/JetBrainsMono-OFL-1.1.txt\`).
`;

  if (missing.length) throw new Error(`no licence text for:\n${missing.join("\n")}`);

  // write: the vendor dir keeps react.js (pinned separately) and VERSION (written by build_vendor.sh)
  writeFileSync(join(OUT, "horizon-ui.js"), hzCode);
  copyFileSync(css, join(OUT, "horizon-ui.css"));
  for (const f of ["LICENSE", "NOTICE"]) copyFileSync(join(HZ, f), join(OUT, f));
  rmSync(join(OUT, "licenses"), { recursive: true, force: true });
  mkdirSync(join(OUT, "licenses"));
  for (const [f, buf] of [...licFiles].sort()) writeFileSync(join(OUT, "licenses", f), buf);
  writeFileSync(join(OUT, "THIRD_PARTY_NOTICES.md"), notices);
  const tw = pkgJson(join(HZ, "node_modules/tailwindcss")).version;
  const reactLine = readFileSync(join(OUT, "VERSION"), "utf8").split("\n").find(l => l.startsWith("react.js:"));
  if (!reactLine) throw new Error("VERSION has no react.js: line to keep");
  writeFileSync(join(OUT, "VERSION"), [
    `${ui.name} ${ui.version} (source, tools/build_vendor.sh with esbuild ${esbuild.version}): horizon-ui.js is window.HorizonUI; react, react-dom and `
      + `react-dom/client from react.js's window globals; react/jsx-runtime bundled from React`,
    `horizon-ui.css: ${ui.name} ${ui.version}'s stylesheet, tailwindcss ${tw} --minify`,
    reactLine,
  ].join("\n") + "\n");
} finally {
  rmSync(work, { recursive: true, force: true });
}
