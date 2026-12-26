// Airgapped Dependency, the browser engine: does what airgap.py does (scan, resolve, pack) with no Python and no
// server. Works in a page and in Node 18+ (the tests compare it with airgap.py). Needs docs/data.js loaded first.
// Required Notice: Copyright Matthew Armstrong (https://github.com/The-Dorkknight)
// Licensed under the PolyForm Noncommercial License 1.0.0. No warranty.
(function () {
"use strict";
const D = globalThis.AIRGAP_DATA;
const enc = new TextEncoder(), dec = new TextDecoder();
const set = (a) => new Set(a);
const SKIP = set(D.SKIP_DIRS), DEV = set(D.DEV_DIRS), STD = set(D.STDLIB), OFFPYPI = set(D.NOT_ON_PYPI);
const own = (o, k) => (Object.prototype.hasOwnProperty.call(o, k) ? o[k] : undefined);
const canon = (n) => n.replace(/[-_.]+/g, "-").toLowerCase();
const safeName = (n) => n.replace(/[^A-Za-z0-9._-]+/g, "-").replace(/^[-.]+|[-.]+$/g, "") || "project";
const cmp = (a, b) => (a < b ? -1 : a > b ? 1 : 0);
const pause = () => new Promise((r) => setTimeout(r, 0));

// ------------------------------------------------------------------------------------------------ reading Python
// A small tokenizer: enough to find imports without being fooled by strings, comments or brackets.
function logicalLines(src) {
  const lines = [];
  let i = src.charCodeAt(0) === 0xfeff ? 1 : 0, depth = 0, toks = [], indent = 0, fresh = true;
  const open = [];
  const n = src.length;
  const flush = () => { if (toks.length) lines.push({ indent, toks }); toks = []; fresh = true; };
  while (i < n) {
    if (fresh && !depth) {
      let w = 0;
      while (i < n && (src[i] === " " || src[i] === "\t" || src[i] === "\f")) { w = src[i] === "\t" ? (w | 7) + 1 : w + 1; i++; }
      indent = w; fresh = false;
      if (i >= n) break;
    }
    const c = src[i];
    if (c === "\n" || c === "\r") { if (c === "\r" && src[i + 1] === "\n") i++; i++; if (!depth) flush(); continue; }
    if (c === " " || c === "\t" || c === "\f") { i++; continue; }
    if (c === "#") { while (i < n && src[i] !== "\n" && src[i] !== "\r") i++; continue; }
    if (c === "\\") { i++; if (src[i] === "\r") i++; if (src[i] === "\n") i++; continue; }
    const s = /^([A-Za-z]{0,2})("""|'''|"|')/.exec(src.substr(i, 5));
    if (s && /^(|r|u|b|f|t|br|rb|fr|rf|tr|rt)$/i.test(s[1])) {
      const q = s[2], start = (i += s[0].length);
      for (;;) {
        if (i >= n || (q.length === 1 && (src[i] === "\n" || src[i] === "\r"))) throw new Error("SyntaxError: a string is not closed");
        if (src[i] === "\\") { i += src[i + 1] === "\r" && src[i + 2] === "\n" ? 3 : 2; continue; }
        if (src.startsWith(q, i)) break;
        i++;
      }
      toks.push({ t: "s", v: src.slice(start, i), plain: /^(|r|u)$/i.test(s[1]) });
      i += q.length;
      continue;
    }
    const w = /^[\p{L}\p{N}_]+/u.exec(src.slice(i, i + 200));
    if (w) { toks.push({ t: "n", v: w[0] }); i += w[0].length; continue; }
    if ("([{".includes(c)) { depth++; open.push(c); }
    if (")]}".includes(c)) {
      if (open.pop() !== { ")": "(", "]": "[", "}": "{" }[c]) throw new Error("SyntaxError: brackets do not match");
      depth--;
    }
    toks.push({ t: "o", v: c });
    i++;
  }
  if (depth) throw new Error("SyntaxError: a bracket is not closed");
  flush();
  return lines;
}

const BLOCK = set(["if", "elif", "else", "for", "while", "try", "except", "finally", "with", "def", "class", "async", "match", "case"]);

function imports(src) {
  const found = [], stack = [];              // stack: open blocks {indent, tr?}; tr = {handles}, set by its excepts
  const last = {};                           // indent -> the try that an except/else/finally at that indent belongs to
  const add = (name, always) => found.push({ name, always, trys: stack.filter((b) => b.tr && b.body).map((b) => b.tr) });
  const simple = (t) => {
    if (!t.length) return;
    if (t[0].t === "n" && t[0].v === "import") {
      let want = true;
      for (let k = 1; k < t.length; k++) {
        if (want && t[k].t === "n") { add(t[k].v, false); want = false; } else if (t[k].v === "," && t[k].t === "o") want = true;
      }
    } else if (t[0].t === "n" && t[0].v === "from" && t[1] && t[1].t === "n") add(t[1].v, false);
    for (let k = 0; k + 2 < t.length; k++) {
      if (t[k].t === "n" && (t[k].v === "import_module" || t[k].v === "__import__") && t[k + 1].v === "(" && t[k + 1].t === "o"
          && t[k + 2].t === "s" && t[k + 2].plain && t[k + 3] && t[k + 3].t === "o" && ",)".includes(t[k + 3].v)
          && !(k && t[k - 1].v === "def")) add(t[k + 2].v.split(".")[0], true);
    }
  };
  const statements = (t) => {                // split on ; at bracket depth 0
    let d = 0, cur = [];
    for (const x of t) {
      if (x.t === "o" && "([{".includes(x.v)) d++;
      if (x.t === "o" && ")]}".includes(x.v)) d--;
      if (x.t === "o" && x.v === ";" && !d) { simple(cur); cur = []; } else cur.push(x);
    }
    simple(cur);
  };
  for (const { indent, toks } of logicalLines(src)) {
    while (stack.length && stack[stack.length - 1].indent >= indent) stack.pop();
    const kw = toks[0].t === "n" ? toks[0].v : "";
    let colon = -1;
    if (BLOCK.has(kw)) {
      let d = 0, lam = 0;
      for (let k = 1; k < toks.length; k++) {
        const x = toks[k];
        if (x.t === "n" && x.v === "lambda" && !d) lam++;
        if (x.t !== "o") continue;
        if ("([{".includes(x.v)) d++;
        else if (")]}".includes(x.v)) d--;
        else if (x.v === ":" && !d) { if (lam) lam--; else if (!(toks[k + 1] && toks[k + 1].v === "=")) { colon = k; break; } }
      }
    }
    if (colon < 0) { statements(toks); continue; }
    const head = toks.slice(0, colon), b = { indent };
    if (kw === "try") { b.tr = last[indent] = { handles: false }; b.body = true; }
    if (kw === "except" && last[indent]) {
      const names = head.slice(1).filter((x) => x.t === "n").map((x) => x.v);
      if (!names.length || names.some((v) => /ImportError|ModuleNotFoundError|Exception/.test(v))) last[indent].handles = true;
    }
    simple(head);
    stack.push(b);
    if (colon + 1 < toks.length) { statements(toks.slice(colon + 1)); stack.pop(); }
  }
  return found.map((f) => [f.name, f.always || f.trys.some((t) => t.handles)]);
}

// ------------------------------------------------------------------------------------------------------ scanning
function reqName(line) {
  line = line.split("#")[0].trim();
  if (!line || /^(-|git\+|http)/.test(line)) return null;
  const m = /^([A-Za-z0-9][A-Za-z0-9._-]*)(\[[^\]]*\])?\s*(.*)/.exec(line);
  return m && [m[1] + (m[2] || ""), m[3].split(";")[0].trim()];
}

async function declared(files) {
  const out = new Map(), root = files.filter((f) => !f.path.includes("/")).sort((a, b) => cmp(a.path, b.path));
  const put = (r, v) => { if (r && !out.has(r[0])) out.set(r[0], { spec: r[1], ...v }); };
  for (const f of root) if (/^requirements.*\.txt$/i.test(f.path)) {
    const low = f.path.toLowerCase();
    for (const l of (await f.text()).split(/\r\n|\r|\n/)) put(reqName(l), { source: f.path, dev: low.includes("dev") || low.includes("test") });
  }
  const pp = root.find((f) => f.path === "pyproject.toml");
  const m = pp && /^\s*dependencies\s*=\s*\[([^]*?)\]/m.exec(await pp.text());
  if (m) for (const x of m[1].matchAll(/["']([^"']+)["']/g)) put(reqName(x[1]), { source: "pyproject.toml", dev: false });
  const aj = root.find((f) => f.path === "airgap.json");
  if (aj) {
    try {
      for (const p of JSON.parse(await aj.text()).packages || []) {
        const r = reqName(p);
        if (r) out.set(r[0], { spec: r[1], source: "airgap.json", dev: false });
      }
    } catch (e) { /* not valid JSON: ignored, as airgap.py does */ }
  }
  return out;
}

const skipped = (path) => path.split("/").slice(0, -1).some((d) => SKIP.has(d) || d.startsWith("."));

// files: [{path: "sub/app.py", text(), blob()}], paths relative to the project folder
async function scan(name, files, tick) {
  files = files.filter((f) => !skipped(f.path));
  const py = files.filter((f) => f.path.endsWith(".py")), local = new Set(), imp = new Map(), errors = [];
  for (const f of py) {
    const p = f.path.split("/");
    local.add(p[p.length - 1].slice(0, -3));
    if (p.length > 1) local.add(p[p.length - 2]);
  }
  let k = 0;
  for (const f of py) {
    if (++k % 40 === 0) { if (tick) tick(k, py.length); await pause(); }
    let found;
    try { found = imports(await f.text()); } catch (e) { errors.push(`${f.path}: ${e.message}`); continue; }
    const parts = f.path.split("/"), base = parts[parts.length - 1];
    const dev = (parts.length > 1 && DEV.has(parts[0])) || /^(test_|make_|setup)/.test(base) || base.endsWith("_test.py");
    for (const [n, optional] of found) {
      if (!imp.has(n)) imp.set(n, { files: new Set(), optional: true, dev: true });
      const e = imp.get(n);
      e.files.add(f.path); e.optional = e.optional && optional; e.dev = e.dev && dev;
    }
  }
  const pk = new Map();
  for (const [n, e] of [...imp].sort((a, b) => cmp(a[0].toLowerCase(), b[0].toLowerCase()))) {
    if (STD.has(n) || local.has(n) || n.startsWith("_")) continue;
    const pkg = own(D.PYPI_NAME, n) || n;
    if (!pk.has(pkg)) pk.set(pkg, { package: pkg, imports: [], files: new Set(), optional: true, dev_only: true, on_pypi: !OFFPYPI.has(n), source: "imports", spec: "" });
    const p = pk.get(pkg);
    p.imports.push(n); e.files.forEach((x) => p.files.add(x));
    p.optional = p.optional && e.optional; p.dev_only = p.dev_only && e.dev;
  }
  const like = (s) => s.toLowerCase().replaceAll("_", "-");
  for (const [pkg, r] of await declared(files)) {
    const hit = [...pk.keys()].find((x) => like(x) === like(pkg.split("[")[0]));
    if (hit) {
      const p = pk.get(hit);
      p.spec = r.spec; p.source += " + " + r.source;
      if (!r.dev) p.dev_only = false;
    } else pk.set(pkg, { package: pkg, imports: [], files: new Set(), optional: false, dev_only: r.dev, on_pypi: true, source: r.source, spec: r.spec });
  }
  const packages = [...pk.values()].map((p) => ({
    ...p, files: [...p.files].sort(cmp).slice(0, 12), selected: p.on_pypi && !p.dev_only,
    note: !p.on_pypi ? "comes with its host program (not on PyPI)" : p.dev_only ? "only used by tests / tools / docs"
      : p.optional ? "optional: the code copes without it" : "",
  }));
  packages.sort((a, b) => (a.selected === b.selected ? cmp(a.package.toLowerCase(), b.package.toLowerCase()) : a.selected ? -1 : 1));
  return { project: name, name, python_files: py.length, packages, errors: errors.slice(0, 20) };
}

// ------------------------------------------------------------------------------- versions (PEP 440), rules (PEP 508)
function ver(s) {
  const m = /^\s*v?(?:(\d+)!)?(\d+(?:\.\d+)*)(?:[-_.]?(alpha|a|beta|b|preview|pre|c|rc)[-_.]?(\d*))?(?:-(\d+)|[-_.]?(post|rev|r)[-_.]?(\d*))?(?:[-_.]?(dev)[-_.]?(\d*))?(?:\+([a-z0-9]+(?:[-_.][a-z0-9]+)*))?\s*$/i.exec(s);
  if (!m) return null;
  const rel = m[2].split(".").map(Number), trim = rel.slice();
  while (trim.length > 1 && !trim[trim.length - 1]) trim.pop();
  const pre = m[3] ? [{ a: 0, alpha: 0, b: 1, beta: 1 }[m[3].toLowerCase()] ?? 2, +m[4] || 0] : null;
  const post = m[5] !== undefined ? +m[5] : m[6] ? +m[7] || 0 : null, dev = m[8] ? +m[9] || 0 : null;
  const key = [pre ? pre[0] : post === null && dev !== null ? -1 : 9, pre ? pre[1] : 0, post === null ? -1 : post, dev === null ? Infinity : dev];
  const loc = m[10] ? m[10].toLowerCase().split(/[-_.]/).map((x) => (/^\d+$/.test(x) ? [1, +x] : [0, x])) : null;
  return { epoch: +m[1] || 0, rel, trim, key, pre: !!pre || dev !== null, post, loc, isPre: pre };
}
function vcmp(a, b, local = true) {
  if (a.epoch !== b.epoch) return a.epoch - b.epoch;
  for (let i = 0; i < Math.max(a.trim.length, b.trim.length); i++) { const d = (a.trim[i] || 0) - (b.trim[i] || 0); if (d) return d; }
  for (let i = 0; i < 4; i++) if (a.key[i] !== b.key[i]) return a.key[i] < b.key[i] ? -1 : 1;
  if (!local || (!a.loc && !b.loc)) return 0;
  if (!a.loc || !b.loc) return a.loc ? 1 : -1;
  for (let i = 0; i < Math.max(a.loc.length, b.loc.length); i++) {
    const x = a.loc[i], y = b.loc[i];
    if (!x || !y) return x ? 1 : -1;
    if (x[0] !== y[0]) return x[0] - y[0];
    if (x[1] !== y[1]) return x[1] < y[1] ? -1 : 1;
  }
  return 0;
}
const relEq = (a, b) => a.epoch === b.epoch && !cmp(a.trim.join("."), b.trim.join("."));
function prefix(v, w) {                       // is v inside w.* ?
  return v.epoch === w.epoch && w.rel.every((x, i) => (v.rel[i] || 0) === x) &&
    (!w.isPre || (v.rel.length <= w.rel.length && v.isPre && v.isPre[0] === w.isPre[0] && v.isPre[1] === w.isPre[1]));
}
function parseSpec(s) {
  s = s.trim().replace(/^\((.*)\)$/, "$1");
  return s.split(",").map((x) => x.trim()).filter(Boolean).map((x) => {
    const m = /^(===|==|!=|~=|<=|>=|<|>)\s*(\S+)$/.exec(x);
    if (!m) throw new Error(`cannot read the version rule "${x}"`);
    const star = m[2].endsWith(".*"), v = ver(star ? m[2].slice(0, -2) : m[2]);
    if (!v && m[1] !== "===") throw new Error(`cannot read the version rule "${x}"`);
    return { op: m[1], raw: m[2], star, v };
  });
}
function okSpec(v, raw, rules) {
  return rules.every(({ op, raw: want, star, v: w }) => {
    if (op === "===") return raw.toLowerCase() === want.toLowerCase();
    const loc = !!w.loc;
    if (op === "==") return star ? prefix(v, w) : vcmp(v, w, loc) === 0;
    if (op === "!=") return star ? !prefix(v, w) : vcmp(v, w, loc) !== 0;
    if (op === "~=") return vcmp(v, w, false) >= 0 && prefix(v, { epoch: w.epoch, rel: w.rel.slice(0, -1) });
    if (op === ">=") return vcmp(v, w, false) >= 0;
    if (op === "<=") return vcmp(v, w, false) <= 0;
    if (op === ">") return vcmp(v, w, false) > 0 && !(v.post !== null && w.post === null && relEq(v, w));
    return vcmp(v, w, false) < 0 && !(v.pre && !w.pre && v.post === w.post && relEq(v, w));
  });
}
function parseReq(s) {
  const m = /^\s*([A-Za-z0-9](?:[A-Za-z0-9._-]*[A-Za-z0-9])?)\s*(?:\[([^\]]*)\])?\s*([^;]*?)\s*(?:;([^]*))?$/.exec(s);
  if (!m) throw new Error(`cannot read the requirement "${s}"`);
  if (m[3].startsWith("@")) throw new Error(`"${s}" is a direct link, not a PyPI package`);
  const extras = (m[2] || "").split(",").map((x) => x.trim()).filter(Boolean);
  return { name: m[1], extras, spec: m[3].replace(/^\((.*)\)$/, "$1").replace(/\s+/g, ""), rules: parseSpec(m[3]), marker: (m[4] || "").trim() };
}
function marker(text, env) {
  if (!text) return true;
  const t = text.match(/"[^"]*"|'[^']*'|[()]|===|==|!=|~=|<=|>=|<|>|[A-Za-z_.]+/g) || [];
  let i = 0;
  const val = () => { const x = t[i++]; return /^["']/.test(x) ? { v: x.slice(1, -1) } : { v: own(env, x.replace("python_implementation", "platform_python_implementation").replace(/^platform_platform_/, "platform_")) ?? "", k: x }; };
  const atom = () => {
    if (t[i] === "(") { i++; const r = or(); i++; return r; }
    const a = val(); let op = t[i++];
    if (op === "not") { i++; op = "not in"; }
    const b = val();
    if (a.k === "extra" || b.k === "extra") { a.v = canon(a.v); b.v = canon(b.v); }
    if (op === "in") return b.v.includes(a.v);
    if (op === "not in") return !b.v.includes(a.v);
    const verKey = /version|release/.test((a.k || "") + (b.k || "")), star = b.v.endsWith(".*");
    const x = ver(a.v), y = ver(star ? b.v.slice(0, -2) : b.v);
    if (verKey && x && y) return okSpec(x, a.v, [{ op, raw: b.v, star, v: y }]);
    return { "==": a.v === b.v, "===": a.v === b.v, "!=": a.v !== b.v, "<": a.v < b.v, ">": a.v > b.v, "<=": a.v <= b.v, ">=": a.v >= b.v }[op];
  };
  const and = () => { let r = atom(); while (t[i] === "and") { i++; const n = atom(); r = r && n; } return r; };
  const or = () => { let r = and(); while (t[i] === "or") { i++; const n = and(); r = r || n; } return r; };
  return or();
}
function targetEnv(target, python) {
  const full = python.split(".").length >= 3 ? python : python + ".0";
  return { ...D.ENV[target], python_version: full.split(".").slice(0, 2).join("."), python_full_version: full, implementation_version: full };
}

// --------------------------------------------------------------------------------- which wheel fits the target
// Lower is better, -1 = does not fit. The build for the OLDEST system wins, because we do not know how old theirs is.
function platRank(p, target) {
  if (p === "any") return 1000;
  const t = D.TARGETS[target];
  if (t.os === "windows") return p === t.platform ? 0 : -1;
  if (t.os === "macos") {
    const m = /^macosx_(\d+)_(\d+)_(.+)$/.exec(p), arm = target.endsWith("arm64");
    if (!m) return -1;
    const v = +m[1] * 100 + +m[2], top = arm ? 1400 : 1100, base = arm ? 1100 : 1009;
    if (v > top || !(arm ? ["arm64", "universal2"] : ["x86_64", "universal2", "intel", "fat64", "fat3", "universal"]).includes(m[3])) return -1;
    return (v <= base ? base - v : 1000 + v) + (m[3] === "arm64" || m[3] === "x86_64" ? 0 : 0.5);
  }
  const arch = target.slice(6);
  if (p === "linux_" + arch) return 90;
  const old = { ["manylinux1_" + arch]: 5, ["manylinux2010_" + arch]: 12, ["manylinux2014_" + arch]: 17 }[p];
  const m = new RegExp(`^manylinux_2_(\\d+)_${arch}$`).exec(p), g = old || (m ? +m[1] : 99);
  return g > 28 ? -1 : g;
}
function wheelRank(file, pyver, target) {     // [abi rank, platform rank, -build] or null
  const m = /^(.+?)-([^-]+)(?:-(\d[^-]*))?-([^-]+)-([^-]+)-([^-]+)\.whl$/.exec(file);
  if (!m) return null;
  const [maj, min] = pyver.split(".").map(Number), cp = `cp${maj}${min}`;
  let best = null;
  for (const py of m[4].split(".")) for (const abi of m[5].split(".")) for (const plat of m[6].split(".")) {
    const pr = platRank(plat, target);
    if (pr < 0) continue;
    const x = /^(cp|py)(\d)(\d*)$/.exec(py);
    if (!x || +x[2] !== maj) continue;
    const sub = x[3] === "" ? -1 : +x[3], any = plat === "any";
    if (sub > min) continue;
    let r;
    if (!any && x[1] === "cp" && sub === min && (abi === cp || abi === cp + "m")) r = 0;
    else if (!any && x[1] === "cp" && abi === "abi3" && sub >= 2) r = 1 + (min - sub);
    else if (!any && x[1] === "cp" && sub === min && abi === "none") r = 50;
    else if (abi === "none" && x[1] === "py") r = (any ? 200 : 100) + (sub === -1 ? 1 : sub === min ? 0 : 2 + min - sub);
    else if (abi === "none" && any && x[1] === "cp" && sub === min) r = 199;
    else continue;
    if (!best || r < best[0] || (r === best[0] && pr < best[1])) best = [r, pr, -(parseInt(m[3], 10) || 0)];
  }
  return best && { rank: best, version: m[2] };
}

// ---------------------------------------------------------------------------------------- PyPI, and the resolver
const INDEX = "https://pypi.org/simple/";
async function get(url, opt) {
  let err;
  for (let i = 0; i < 3; i++) {
    try {
      const r = await fetch(url, opt);
      if (r.status < 500 && r.status !== 429) return r;
      err = new Error(`HTTP ${r.status}`);
    } catch (e) { if (e.name === "AbortError") throw new Error("stopped"); err = e; }
    await new Promise((r) => setTimeout(r, 600 * (i + 1)));
  }
  throw new Error(`${new URL(url).hostname} could not be reached (${err.message})`);
}

function makeIndex(target, python, signal) {
  const pyver = python.split(".").slice(0, 2).join("."), full = ver(python), cache = new Map(), metas = new Map();
  async function candidates(name) {
    const k = canon(name);
    if (!cache.has(k)) cache.set(k, (async () => {
      const r = await get(INDEX + k + "/", { headers: { Accept: "application/vnd.pypi.simple.v1+json" }, signal });
      if (r.status === 404) return { missing: true, list: [], sdist: false };
      if (!r.ok) throw new Error(`pypi.org answered ${r.status} for ${k}`);
      const by = new Map(), files = (await r.json()).files;
      for (const f of files) {
        if (!f.filename.endsWith(".whl")) continue;
        try { if (f["requires-python"] && !okSpec(full, python, parseSpec(f["requires-python"]))) continue; } catch (e) { continue; }
        const w = wheelRank(f.filename, pyver, target), v = w && ver(w.version);
        if (!v) continue;
        const c = { file: f, v, raw: w.version, rank: w.rank, yanked: !!f.yanked }, o = by.get(w.version);
        const better = !o || c.rank[0] - o.rank[0] || c.rank[1] - o.rank[1] || c.rank[2] - o.rank[2];
        if (!o || better < 0) by.set(w.version, c);
      }
      return { list: [...by.values()].sort((a, b) => vcmp(b.v, a.v)), sdist: files.some((f) => !f.filename.endsWith(".whl")) };
    })());
    return cache.get(k);
  }
  async function requires(c) {
    if (!metas.has(c.file.url)) metas.set(c.file.url, (async () => {
      let text;
      if (c.file["core-metadata"]) {
        const r = await get(c.file.url + ".metadata", { signal });
        if (r.ok) text = await r.text();
      }
      if (text === undefined) {               // an old wheel: read it from inside the file
        const z = await readZip(await download(c, () => {}));
        const m = z.filter((e) => e.path.endsWith(".dist-info/METADATA")).sort((a, b) => a.path.length - b.path.length)[0];
        text = m ? await m.text() : "";
      }
      const head = text.split(/\r?\n\r?\n/)[0].replace(/\r?\n[ \t]+/g, " ");
      return [...head.matchAll(/^Requires-Dist:\s*(.+)$/gim)].map((x) => x[1]);
    })());
    return metas.get(c.file.url);
  }
  const blobs = new Map();
  async function download(c, progress) {
    if (blobs.has(c.file.url)) return blobs.get(c.file.url);
    const b = await fetchBlob(c.file.url, progress, signal);
    if (c.file.hashes && c.file.hashes.sha256 && (await sha256(b)) !== c.file.hashes.sha256) throw new Error(`${c.file.filename}: checksum is wrong, not used`);
    blobs.set(c.file.url, b);
    return b;
  }
  return { candidates, requires, download };
}

// Newest version that suits every rule found so far; start again whenever a new rule appears. If the newest one asks
// for something that cannot be met, older versions of it are tried (a simple form of pip's backtracking).
async function resolve(roots, target, python, index, say) {
  const env = targetEnv(target, python), banned = new Map(), failed = new Map();
  const notes = new Set();
  for (let round = 0; round < 60; round++) {
    const need = new Map(), queue = [], picked = new Map();
    let clash = null;
    const want = (r, from, extra) => {
      if (r.marker && !marker(r.marker, { ...env, extra })) return;
      const k = canon(r.name);
      if (!need.has(k)) need.set(k, { name: r.name, rules: [], specs: [], extras: new Set(), from: [] });
      const n = need.get(k), before = n.specs.length + n.extras.size, first = !n.from.length;
      if (r.spec && !n.specs.includes(r.spec)) { n.specs.push(r.spec); n.rules.push(...r.rules); }
      r.extras.forEach((e) => n.extras.add(canon(e)));
      n.from.push(from);
      if (first || n.specs.length + n.extras.size !== before) queue.push(k);
    };
    for (const x of roots) want(parseReq(x), null, "");
    while (queue.length && !clash) {
      await Promise.all(queue.map((k) => index.candidates(k).catch(() => {})));      // fetch side by side
      const k = queue.shift(), n = need.get(k), label = n.name + n.specs.join(",");
      if (failed.has(k)) continue;
      const { list, sdist, missing } = await index.candidates(k);
      const fits = list.filter((c) => okSpec(c.v, c.raw, n.rules) && !(banned.get(k) || new Set()).has(c.raw));
      const pinned = n.rules.some((r) => (r.op === "==" && !r.star) || r.op === "==="), wantPre = n.rules.some((r) => r.v && r.v.pre);
      const good = fits.filter((c) => !c.yanked || pinned);
      const c = good.find((x) => !x.v.pre || wantPre) || (list.every((x) => x.v.pre) ? good[0] : undefined);
      if (!c) {
        const by = n.from.filter(Boolean).pop(), parent = by && picked.get(by);
        const why = missing ? "not on PyPI" : !list.length && sdist ? "only source code on PyPI, no ready-made wheel for this target"
          : !list.length ? "no wheel for this target and Python version" : "no version suits every rule";
        if (parent && !missing && !roots.some((r) => canon(parseReq(r).name) === k)) {
          const older = (await index.candidates(by)).list.filter((x) => vcmp(x.v, parent.v) < 0 && okSpec(x.v, x.raw, need.get(by).rules));
          const tries = banned.get(by) || new Set();
          if (older.length && tries.size < 8) { banned.set(by, tries.add(parent.raw)); clash = `${by} ${parent.raw} needs ${label}: ${why}; trying an older ${by}`; break; }
        }
        failed.set(k, { label, why });
        clash = `${label}: ${why}`;
        for (const b of n.from) if (b) banned.delete(b);                              // no older one helped: use the newest
        break;
      }
      picked.set(k, c);
      for (const line of await index.requires(c)) {
        let r;
        try { r = parseReq(line); } catch (e) { if (!notes.has(line)) { notes.add(line); say(`  ! ${k}: skipped a line I cannot read: ${line}`); } continue; }
        for (const e of ["", ...n.extras]) want(r, k, e);
      }
    }
    if (clash) { say("  " + clash); continue; }
    return { picked: [...picked.entries()].sort((a, b) => cmp(a[0], b[0])).map((x) => x[1]), failed: [...failed.values()] };
  }
  throw new Error("these packages have rules that fight each other; pin a version, or use the downloaded app");
}

// ------------------------------------------------------------------------------------- files, checksums, zip files
async function fetchBlob(url, progress, signal) {
  const r = await get(url, { signal });
  if (!r.ok) throw new Error(`HTTP ${r.status}`);
  const total = +r.headers.get("Content-Length") || 0, rd = r.body.getReader();
  let parts = [], done = 0, blobs = [];
  for (;;) {
    let x;
    try { x = await rd.read(); } catch (e) { throw new Error(signal && signal.aborted ? "stopped" : `the download broke off (${e.message})`); }
    if (x.done) break;
    parts.push(x.value); done += x.value.length; progress(done, total);
    if (parts.length > 256) { blobs.push(new Blob(parts)); parts = []; }              // let the browser move it out of RAM
  }
  return new Blob([...blobs, ...parts]);
}
async function sha256(blob) {
  if (blob.size > 1.9e9) throw new Error("a single file over 1.9 GB is too big for the browser; use the downloaded app");
  const h = await crypto.subtle.digest("SHA-256", await blob.arrayBuffer());
  return [...new Uint8Array(h)].map((b) => b.toString(16).padStart(2, "0")).join("");
}
const CRC = (() => { const t = new Uint32Array(256); for (let i = 0; i < 256; i++) { let c = i; for (let k = 0; k < 8; k++) c = c & 1 ? (c >>> 1) ^ 0xedb88320 : c >>> 1; t[i] = c; } return t; })();
async function crc32(blob) {
  let c = 0xffffffff;
  for (let o = 0; o < blob.size; o += 1 << 23) {
    const b = new Uint8Array(await blob.slice(o, o + (1 << 23)).arrayBuffer());
    for (let i = 0; i < b.length; i++) c = CRC[(c ^ b[i]) & 255] ^ (c >>> 8);
    await pause();
  }
  return (c ^ 0xffffffff) >>> 0;
}
async function makeZip(files) {               // stored, not squeezed: wheels are zip files already
  const parts = [], central = [], now = new Date();
  const time = (now.getHours() << 11) | (now.getMinutes() << 5) | (now.getSeconds() >> 1);
  const date = ((now.getFullYear() - 1980) << 9) | ((now.getMonth() + 1) << 5) | now.getDate();
  let off = 0;
  for (const f of files) {
    const name = enc.encode(f.path), crc = await crc32(f.blob), size = f.blob.size, h = new DataView(new ArrayBuffer(46));
    if (off + size > 4e9 || files.length > 65000) throw new Error("the bundle is over 4 GB, too big for the browser; use the downloaded app");
    h.setUint32(0, 0x02014b50, true); h.setUint16(4, 0x031e, true); h.setUint16(6, 20, true); h.setUint16(8, 0x800, true);
    h.setUint16(12, time, true); h.setUint16(14, date, true); h.setUint32(16, crc, true);
    h.setUint32(20, size, true); h.setUint32(24, size, true); h.setUint16(28, name.length, true);
    h.setUint32(38, ((f.exec ? 0o100755 : 0o100644) << 16) >>> 0, true); h.setUint32(42, off, true);
    const l = new DataView(new ArrayBuffer(30));
    l.setUint32(0, 0x04034b50, true);
    for (let i = 0; i < 26; i += 2) l.setUint16(4 + i, h.getUint16(6 + i, true), true);
    parts.push(l.buffer, name, f.blob); central.push(h.buffer, name);
    off += 30 + name.length + size;
  }
  const csize = central.reduce((n, x) => n + x.byteLength, 0), e = new DataView(new ArrayBuffer(22));
  e.setUint32(0, 0x06054b50, true); e.setUint16(8, files.length, true); e.setUint16(10, files.length, true);
  e.setUint32(12, csize, true); e.setUint32(16, off, true);
  return new Blob([...parts, ...central, e.buffer], { type: "application/zip" });
}
async function readZip(blob) {
  const tail = new DataView(await blob.slice(Math.max(0, blob.size - 66000)).arrayBuffer());
  let p = tail.byteLength - 22;
  while (p >= 0 && tail.getUint32(p, true) !== 0x06054b50) p--;
  if (p < 0) throw new Error("this is not a zip file");
  const count = tail.getUint16(p + 10, true), size = tail.getUint32(p + 12, true), at = tail.getUint32(p + 16, true);
  if (at === 0xffffffff) throw new Error("this zip is too big for the browser (zip64)");
  const cd = new DataView(await blob.slice(at, at + size).arrayBuffer()), out = [];
  for (let i = 0, o = 0; i < count; i++) {
    if (cd.getUint32(o, true) !== 0x02014b50) throw new Error("this zip file is damaged");
    const method = cd.getUint16(o + 10, true), csize = cd.getUint32(o + 20, true), nl = cd.getUint16(o + 28, true);
    const local = cd.getUint32(o + 42, true), mode = cd.getUint32(o + 38, true) >>> 16;
    const path = dec.decode(new Uint8Array(cd.buffer, o + 46, nl)).replaceAll("\\", "/");
    o += 46 + nl + cd.getUint16(o + 30, true) + cd.getUint16(o + 32, true);
    if (path.endsWith("/") || path.startsWith("/") || path.split("/").includes("..")) continue;
    const get = async () => {
      const h = new DataView(await blob.slice(local, local + 30).arrayBuffer());
      const s = local + 30 + h.getUint16(26, true) + h.getUint16(28, true), raw = blob.slice(s, s + csize);
      if (method === 0) return raw;
      if (method !== 8) throw new Error(`${path}: packed in a way I cannot read`);
      return new Response(raw.stream().pipeThrough(new DecompressionStream("deflate-raw"))).blob();
    };
    out.push({ path, exec: !!(mode & 0o111), blob: get, text: async () => (await get()).text() });
  }
  return out;
}

// ------------------------------------------------------------------------------------------------ the bundle itself
const fill = (tpl, v) => tpl.replace(/\{\{|\}\}|\{(\w+)\}/g, (m, k) => (m === "{{" ? "{" : m === "}}" ? "}" : v[k]));  // = str.format
const winText = (s) => s.replace(/\n/g, "\r\n");

function scripts(project, target, python, pyFile, app, extras) {
  const t = D.TARGETS[target], [maj, min] = python.split("."), pyver = `${maj}.${min}`, mm = maj + min;
  const base = { version: D.VERSION, project, target, pyver }, out = { "install_check.py": D.CHECK_PY };
  let runner;
  if (t.os === "windows") {
    out["Install.bat"] = winText(fill(D.WIN_BAT, { ...base, mm, py_file: pyFile || "none.exe", folder: t.folder.replace("{mm}", mm), app_block: app ? fill(D.WIN_APP_BLOCK, { app }) : "" }));
    runner = "Install.bat";
  } else {
    const names = t.os === "macos" ? ["Install.command", "Install.sh"] : ["Install.sh"];
    for (const me of names) out[me] = fill(D.UNIX_SH, { ...base, pymaj: maj, pymin: min, py_file: pyFile, me, app_block: app ? fill(D.UNIX_APP_BLOCK, { app }) : "" });
    runner = names[0];
  }
  const extras_txt = extras.length ? "\nExtras (in extras/, not installed automatically):\n" + extras.map((e) => "  " + e).join("\n") + "\n" : "";
  const readme = fill(D.README_OFFLINE, { ...base, runner, extras_txt });
  out["README-OFFLINE.txt"] = t.os === "windows" ? winText(readme) : readme;
  return out;
}
function pythonFile(target, python) { const f = D.TARGETS[target].py_file; return f ? f.replace("{v}", python) : ""; }
function pythonUrl(target, python) { const f = pythonFile(target, python); return f ? `https://www.python.org/ftp/python/${python}/${f}` : null; }

// o: {name, packages, target, python, pythonBlob, app: [{path, blob(), exec}], extras: [{name, blob}], extraUrls, say, signal}
async function build(o) {
  const say = o.say || (() => {}), t0 = Date.now(), { target, python } = o;
  if (!own(D.TARGETS, target)) throw new Error("unknown target " + target);
  if (!/^3\.\d+(\.\d+)?$/.test(python)) throw new Error('the Python version must look like "3.12.10"');
  const stop = () => { if (o.signal && o.signal.aborted) throw new Error("stopped"); };
  const project = o.name ? safeName(o.name) : "packages", pyver = python.split(".").slice(0, 2).join(".");
  const top = `${project}-airgap-${target}-py${pyver}`, files = [], failed = [];
  say(`Airgapped Dependency ${D.VERSION} (in the browser): ${top}`);
  const roots = o.packages.map((p) => p.trim()).filter(Boolean), index = o.index || makeIndex(target, python, o.signal);
  say(`1/5 Asking pypi.org what ${target}, Python ${pyver} needs: ${roots.join(", ") || "(none)"} + pip`);
  const r = await resolve([...roots, "pip"], target, python, index, say);
  stop();
  const total = r.picked.reduce((n, c) => n + (c.file.size || 0), 0);
  say(`  ${r.picked.length} wheel(s), ${(total / 1e6).toFixed(1)} MB to download`);
  let done = 0, beat = Date.now();
  for (const c of r.picked) {
    const blob = await index.download(c, (n) => {
      if (Date.now() - beat > 2000) { beat = Date.now(); say(`  ... ${((done + n) / 1e6).toFixed(1)} MB of ${(total / 1e6).toFixed(1)} MB`); }
    });
    done += blob.size; stop();
    files.push({ path: "wheels/" + c.file.filename, blob });
    say(`  ${c.file.filename} (${(blob.size / 1e6).toFixed(2)} MB, checksum ok)`);
  }
  for (const f of r.failed) { failed.push(f.label); say(`  ! ${f.label}: ${f.why}`); }
  const pyName = pythonFile(target, python);
  let py = "";
  if (o.pythonBlob && pyName) { py = pyName; files.push({ path: "python/" + py, blob: o.pythonBlob }); say(`2/5 Python installer: ${py}, ${(o.pythonBlob.size / 1e6).toFixed(1)} MB`); }
  else say("2/5 Python installer: " + (pyName ? "left out, so the offline PC must already have Python " + pyver : "not used on Linux (the system python3 is used)"));
  const extras = [];
  say(`3/5 Extras: ${(o.extras || []).length + (o.extraUrls || []).length || "none"}`);
  const addExtra = (name, blob) => {
    let fn = name.replace(/[^A-Za-z0-9._-]+/g, "_") || "extra.bin";
    while (extras.includes(fn)) fn = "_" + fn;
    files.push({ path: "extras/" + fn, blob }); extras.push(fn); say("  " + fn);
  };
  for (const e of o.extras || []) addExtra(e.name, e.blob);
  for (const u of o.extraUrls || []) {
    try {
      const parts = u.replace(/\/+$/, "").split("/").map((x) => x.split("?")[0]), last = parts.pop();
      addExtra(last === "download" ? parts.pop() : last, await fetchBlob(u, () => {}, o.signal));
    } catch (e) { stop(); failed.push(u); say(`  ! ${u}: that site does not let a web page fetch it. Download it yourself and add it with "Add files".`); }
  }
  let app = "";
  if (o.app && o.app.length) {
    app = project; let n = 0;
    for (const f of o.app) {
      if (f.path.split("/").some((d) => SKIP.has(d))) continue;
      files.push({ path: `app/${app}/${f.path}`, blob: await f.blob(), exec: f.exec || /\.(sh|command)$/.test(f.path) }); n++;
      if (n % 100 === 0) { stop(); await pause(); }
    }
    say(`4/5 App copy: ${n} file(s) from ${o.name}`);
  } else say("4/5 App copy: left out");
  say("5/5 Installer and checksums");
  const reqs = r.picked.filter((c) => !/^pip-/.test(c.file.filename)).map((c) => { const p = c.file.filename.split("-"); return `${p[0].replaceAll("_", "-")}==${p[1]}`; });
  const text = { "requirements.txt": "# installed offline from wheels/ by Airgapped Dependency\n" + reqs.join("\n") + "\n", ...scripts(project, target, python, py, app, extras) };
  for (const [path, s] of Object.entries(text)) files.push({ path, blob: new Blob([s]), exec: /\.(sh|command)$/.test(path) });
  const sums = {};
  beat = Date.now();
  for (const f of files) {
    sums[f.path] = { sha256: await sha256(f.blob), bytes: f.blob.size }; stop();
    if (Date.now() - beat > 2000) { beat = Date.now(); say(`  ... checksums: ${Object.keys(sums).length} of ${files.length} files`); }
  }
  const d = new Date(), two = (x) => String(x).padStart(2, "0");
  const manifest = { tool: `airgapped-dependency ${D.VERSION} (web)`, built: `${d.getFullYear()}-${two(d.getMonth() + 1)}-${two(d.getDate())} ${two(d.getHours())}:${two(d.getMinutes())}`,
    project, target, python, python_installer: py, requirements: reqs, extras, failed, files: sums };
  files.push({ path: "manifest.json", blob: new Blob([JSON.stringify(manifest, null, 1)]) });
  const zip = await makeZip(files.map((f) => ({ ...f, path: `${top}/${f.path}` })));
  say(`Done in ${Math.round((Date.now() - t0) / 1000)} s: ${(zip.size / 1e6).toFixed(1)} MB`);
  if (failed.length) say("! Missing from the bundle: " + failed.join(", "));
  return { zipBlob: zip, zipName: top + ".zip", wheels: r.picked.map((c) => c.file.filename).sort(cmp), failed, megabytes: +(zip.size / 1e6).toFixed(1), python_installer: py, requirements: reqs };
}

globalThis.Airgap = { D, scan, imports, build, scripts, readZip, makeZip, resolve, makeIndex, pythonFile, pythonUrl, safeName, _t: { ver, vcmp, okSpec, parseSpec, marker, parseReq, wheelRank, targetEnv } };
})();
