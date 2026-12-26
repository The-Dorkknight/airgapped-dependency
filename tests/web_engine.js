// Runs docs/airgap.js in Node for tests/test_web.py. Job on stdin as JSON, answer on stdout as JSON.
// Required Notice: Copyright Matthew Armstrong (https://github.com/The-Dorkknight). PolyForm Noncommercial 1.0.0. No warranty.
const fs = require("fs"), path = require("path");
require("../docs/data.js"); require("../docs/airgap.js");
const W = globalThis.Airgap, job = JSON.parse(fs.readFileSync(0, "utf8"));
function files(root) {
  const out = [];
  const walk = (d, rel) => { for (const e of fs.readdirSync(d, { withFileTypes: true })) {
    const p = path.join(d, e.name), r = rel ? rel + "/" + e.name : e.name;
    if (e.isDirectory()) { if (!W.D.SKIP_DIRS.includes(e.name)) walk(p, r); }
    else if (e.isFile()) out.push({ path: r, text: async () => fs.readFileSync(p, "utf8"), blob: async () => new Blob([fs.readFileSync(p)]) });
  } };
  walk(root, "");
  return out;
}
(async () => {
  let r;
  if (job.do === "scan") r = await W.scan(path.basename(job.root), files(job.root));
  if (job.do === "imports") r = job.sources.map((s) => { try { return W.imports(s); } catch (e) { return "error"; } });
  if (job.do === "specs") r = job.rows.map(([v, s]) => W._t.okSpec(W._t.ver(v), v, W._t.parseSpec(s)));
  if (job.do === "markers") r = job.rows.map(([m, t, e]) => W._t.marker(m, { ...W._t.targetEnv(t, "3.12.10"), extra: e }));
  if (job.do === "scripts") r = W.scripts(...job.args);
  if (job.do === "build") {
    const o = await W.build({ ...job.o, app: job.root ? files(job.root) : null, pythonBlob: job.fake ? new Blob([Buffer.alloc(5000, 7)]) : null });
    fs.writeFileSync(job.out, Buffer.from(await o.zipBlob.arrayBuffer())); delete o.zipBlob; r = o;
  }
  process.stdout.write(JSON.stringify(r));
})().catch((e) => { console.error(e); process.exit(1); });
