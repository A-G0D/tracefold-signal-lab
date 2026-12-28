import {draw} from "./plots.js";

const $ = id => document.getElementById(id);
const storageKey = "tracefold-v1";
const descriptions = {
  ridge: "Learns a local filter from raw and clipped windows on 16 noisy–clean training pairs.",
  butter: "Fourth-order low-pass filter applied forward and backward to preserve phase.",
  median: "Replaces each sample with the local median to suppress impulsive spikes.",
  savgol: "Fits a quadratic polynomial over a moving window to smooth local variations."
};
let meta, preview, sweep, report, timer;
let busy = false;

function status(message, persist=false) {
  clearTimeout(timer);
  $("status").textContent = message;
  if (!persist) timer = setTimeout(() => $("status").textContent = "", 4500);
}

async function api(operation, preset) {
  const response = await fetch("/api/"+operation, preset===undefined ? {} : {
    method:"POST", headers:{"Content-Type":"application/json"},
    body:typeof preset==="string" ? preset : JSON.stringify(preset)
  });
  const result = await response.json();
  if (!response.ok) throw Error(result.error || "Experiment failed.");
  return result;
}

function lock(value) {
  busy = value;
  for (const el of document.querySelectorAll("fieldset, .actions button, #run, #saveReport")) {
    el.disabled = value;
  }
}

function setting(m, value) {
  return value+(m==="butter" ? " Hz" : " samples");
}

function controls(cfg) {
  const m = cfg.method;
  for (const key of ["signal","noise","method","seed","snr"]) $(key).value = cfg[key];
  $("db").textContent = cfg.snr+" dB";
  $("param").textContent = m==="butter" ? "Cutoff frequency" : "Window length";
  $("setting").replaceChildren(...meta.grid[m].map(v => new Option(setting(m,v),v)));
  $("setting").value = cfg[m];
  $("description").textContent = descriptions[m];
}

function element(tag, text) {
  const node = document.createElement(tag);
  if (text instanceof Node) node.append(text);
  else node.textContent = text;
  return node;
}

function table(id, headers, rows, selected=-1) {
  const grid = document.createElement("table");
  const head = grid.createTHead().insertRow();
  headers.forEach(h => head.append(element("th",h)));
  const body = grid.createTBody();
  rows.forEach((values,i) => {
    const row = body.insertRow();
    if (i===selected) row.className = "selected";
    values.forEach(v => row.append(element("td",v)));
  });
  $(id).replaceChildren(grid);
}

const fixed = (v,n=2) => v.toFixed(n);
const signed = x => (x>0 ? "+" : "")+fixed(x);

function comparison(id, scores) {
  const cfg = preview.preset;
  const rows = Object.entries(scores).map(([m,s]) => {
    let name = meta.methods[m] || "Noisy input";
    if (id==="comparison" && m!=="raw") {
      name = element("button",name);
      name.onclick = () => update({...cfg,method:m});
    }
    return [name, m==="raw" ? "—" : setting(m,cfg[m]),
      fixed(s.snr)+(s.sd===undefined ? "" : " ± "+fixed(s.sd)),
      signed(s.snr-scores.raw.snr),fixed(s.rmse,3),fixed(s.distortion)+"%"];
  });
  table(id, ["Method","Setting","SNR (dB)","Gain (dB)","RMSE","Spectral error"],
    rows,Object.keys(scores).indexOf(cfg.method));
}

function render() {
  const cfg = preview.preset;
  const method = cfg.method;
  controls(cfg);
  $("scores").hidden = !sweep;
  $("report").hidden = !report;
  $("title").textContent = meta.signals[cfg.signal];
  $("details").textContent = meta.methods[method]+" · "+setting(method,cfg[method])+" · Seed "+cfg.seed;
  $("scenario").textContent = [meta.signals[cfg.signal], meta.noises[cfg.noise],
    cfg.snr+" dB input", "Seed "+cfg.seed].join("  ·  ");
  const s = preview.scores[method], gain = s.snr-preview.scores.raw.snr;
  $("stats").replaceChildren(...[
    ["Output SNR", fixed(s.snr), "dB"], ["SNR gain", signed(gain), "dB"],
    ["RMSE", fixed(s.rmse,3), ""], ["Spectral error",fixed(s.distortion),"%"]
  ].map(([name,value,unit],i) => {
    const stat = element("div", name);
    const number = element("b", value);
    if (i===1 && gain>0) number.className = "gain";
    number.append(element("small",unit));
    stat.append(number);
    return stat;
  }));
  comparison("comparison",preview.scores);
  draw(preview);
}

async function update(cfg, tune=false) {
  if (busy) return;
  // Disabling a fieldset clears focus. Keep keyboard controls usable after recomputing.
  const focused = document.activeElement;
  lock(true);
  status(tune ? "Evaluating 32 settings on validation records…" : "Computing preview…",true);
  try {
    const nextSweep = tune ? await api("tune",cfg) : null;
    const next = await api("preview", nextSweep?.preset ?? cfg);
    const changed = !preview || Object.keys(next.preset).some(k =>
      k!=="method" && next.preset[k]!==preview.preset[k]);
    report = null;
    if (changed || tune) sweep = nextSweep;
    preview = next;
    $("analysis").parentElement.hidden = false;
    render();
    status(tune ? "Applied the best validation setting for each method." : "");
    try {localStorage.setItem(storageKey,JSON.stringify(next.preset));}
    catch {status("Preview ready. Browser storage unavailable. Export to keep this preset.");}
    return true;
  } catch (error) {
    if (preview) controls(preview.preset);
    status(error.message, !preview);
    return false;
  } finally {
    lock(false);
    if (document.activeElement === document.body && $("controls").contains(focused)) {
      focused.focus({preventScroll:true});
    }
  }
}

function view(benchmark) {
  $("analysis").hidden = benchmark;
  $("benchmark").hidden = !benchmark;
  $("bench").ariaPressed = benchmark;
  $("work").ariaPressed = !benchmark;
  draw(preview);
  if (matchMedia("(max-width:850px)").matches) {
    $(benchmark ? "benchmark" : "analysis").scrollIntoView();
  }
}

$("work").onclick = () => view(false);
$("bench").onclick = () => view(true);
$("controls").onsubmit = e => e.preventDefault();
$("snr").oninput = e => $("db").textContent = e.target.value+" dB";
$("controls").onchange = e => {
  if (!$("controls").reportValidity()) {
    controls(preview.preset);
    status("Use an integer seed from 0 to 999999.");
    return;
  }
  const cfg = {...preview.preset};
  const key = e.target.id==="setting" ? cfg.method : e.target.id;
  cfg[key] = typeof cfg[key]==="number" ? Number(e.target.value) : e.target.value;
  update(cfg);
};
$("reset").onclick = () => update(meta.default);
$("tune").onclick = () => update(preview.preset,true);
$("run").onclick = async () => {
  if (busy) return;
  lock(true);
  status("Scoring eight held-out records…",true);
  try {
    const next = await api("benchmark",preview.preset);
    if (sweep) next.validation = sweep.validation;
    comparison("results",next.summary);
    table("records",["Record","Noisy",...Object.values(meta.methods)],
      next.records.map((row,i) => [i+1,...Object.values(row).map(s => fixed(s.snr))]));
    report = next;
    $("report").hidden = false;
    status("");
  } catch (error) {status(error.message);}
  finally {lock(false);}
};

function save(label, data) {
  const blob = new Blob([JSON.stringify(data,null,2)+"\n"],{type:"application/json"});
  const a = document.createElement("a");
  a.href = URL.createObjectURL(blob);
  a.download = "tracefold-"+label+"-"+preview.preset.signal+"-"+preview.preset.seed+".json";
  a.click();
  setTimeout(() => URL.revokeObjectURL(a.href),1000);
}
$("export").onclick = () => save("preset",preview.preset);
$("saveReport").onclick = () => save("benchmark",report);
$("import").onclick = () => $("file").click();
$("file").onchange = async () => {
  const file = $("file").files[0];
  $("file").value = "";
  if (!file) return;
  if (file.size>4096) return status("Preset exceeds 4 KiB.");
  try {
    const raw = new TextDecoder("utf-8",{fatal:true}).decode(await file.arrayBuffer());
    if (await update(raw)) status("Preset loaded.");
  } catch {status("Cannot read file. Choose a UTF-8 JSON preset.");}
};

function modal(docs) {
  $("docs").hidden = !docs;
  $("validation").hidden = docs;
  $("modal-title").textContent = docs ? "Methods & metrics" : "Validation · mean SNR (dB)";
  $("modal").showModal();
}
$("about").onclick = () => modal(true);
$("scores").onclick = () => {
  const methods = Object.keys(meta.methods);
  const rows = Array.from({length:8},(_,i) => methods.map(m => {
    const value = sweep.grid[m][i], best = sweep.preset[m]===value;
    const label = element(best ? "b" : "span",value+" → "+fixed(sweep.validation[m][i]));
    if (best) label.className = "winner";
    return label;
  }));
  table("validation",methods.map(m=>meta.methods[m]+(m==="butter"?" (Hz)":" (samples)")),rows);
  modal(false);
};

async function init() {
  meta = await api("config");
  for (const k of ["method","signal","noise"]) {
    for (const [value,name] of Object.entries(meta[k+"s"])) $(k).add(new Option(name,value));
  }
  let cached;
  try {cached = localStorage.getItem(storageKey);} catch { /* Storage is optional. */ }
  if (cached && await update(cached)) return;
  if (await update(meta.default) && cached) status("Saved preset unavailable. Loaded defaults.");
}
init().catch(() => status("Could not load Tracefold. Check the local server and reload.",true));
