const $ = id => document.getElementById(id);
const left = 39, top = 9, fs = 1024;
let data;
const colors = getComputedStyle(document.documentElement);
const palette = ["111839", "283686", "5942b4", "a744a0", "ec6765", "ffb553", "fff5ac"]
  .map(hex => hex.match(/../g).map(x => parseInt(x, 16)));

function color(db) {
  const x = Math.min(6, Math.max(0, (db + 70) / 70 * 6));
  const i = Math.min(5, Math.floor(x));
  return palette[i].map((v, j) => v + (palette[i+1][j] - v) * (x - i));
}

function frame(id) {
  const canvas = $(id);
  const scale = window.devicePixelRatio || 1;
  const width = canvas.clientWidth, height = canvas.clientHeight;
  canvas.width = width * scale;
  canvas.height = height * scale;
  const ctx = canvas.getContext("2d");
  ctx.scale(scale, scale);
  ctx.font = "11px monospace";
  ctx.fillStyle = "#5d6e85";
  ctx.textBaseline = "middle";
  ctx.strokeStyle = "#e7ebf2";
  return {canvas, ctx, w:width-left-26, h:height-top-(id === "waveform" ? 10 : 27)};
}

function axes({canvas, ctx, w, h}, start, end, limit) {
  const heat = canvas.id === "heat";
  const count = w < 450 ? 4 : 8;
  ctx.beginPath();
  ctx.textAlign = "center";
  for (let i=0; i<=count; i++) {
    const x = left + w*i/count;
    if (canvas.id !== "waveform") {
      const s = start + (end-start)*i/count;
      ctx.fillText((s/fs).toFixed(3)+"s", x, top + h + 16);
    }
    ctx.moveTo(x,top);
    ctx.lineTo(x,top+h);
  }
  ctx.textAlign = "right";
  const levels = canvas.id === "residual" ? 2 : 4;
  for (let i=0; i<=levels; i++) {
    const y = top+h*i/levels;
    const value = heat ? 512*(1-i/levels) : limit*(1-2*i/levels);
    ctx.fillText(heat && i===0 ? "512Hz" : String(value), left-7, y);
    ctx.moveTo(left,y);
    ctx.lineTo(left+w,y);
  }
  ctx.stroke();
}

function hover({canvas,w,h}, describe) {
  const parent = canvas.parentNode;
  let box = parent.querySelector(".tip");
  if (!box) {
    box = document.createElement("div");
    box.className = "tip";
    parent.append(box);
  }
  box.hidden = true;
  canvas.onpointermove = e => {
    const u = (e.offsetX-left)/w, v = (e.offsetY-top)/h;
    box.hidden = u<0 || v<0 || u>1 || v>1;
    if (box.hidden) return;
    box.textContent = describe(u, v);
    const x = u < .5 ? e.offsetX+9 : e.offsetX-box.offsetWidth-9;
    box.style.left = Math.max(0, Math.min(x,canvas.clientWidth-box.offsetWidth))+"px";
  };
  canvas.onpointerleave = () => box.hidden = true;
}

function lines(id, keys, start, end) {
  const f = frame(id), {ctx,w,h} = f;
  const traces = data.traces;
  const peak = Math.max(...keys.flatMap(k => traces[k].slice(start,end).map(Math.abs)));
  const limit = Math.max(.5, Math.ceil(peak*2)/2);
  axes(f,start,end,limit);
  for (const k of keys) {
    ctx.beginPath();
    ctx.strokeStyle = colors.getPropertyValue("--"+k).trim();
    ctx.setLineDash(k === "clean" ? [5,3] : []);
    ctx.lineWidth = {raw:1, clean:2, output:2.1, residual:1.3}[k];
    for (let i=start; i<end; i++) {
      ctx.lineTo(left+w*(i-start)/(end-start), top+h*(1-traces[k][i]/limit)/2);
    }
    ctx.stroke();
  }
  hover(f, u => {
    const i = Math.min(end-1, Math.round(start+u*(end-start)));
    return [(i/fs).toFixed(4)+" s", ...keys.map(k =>
      (k==="residual" ? "Residual" : $(k).textContent)+"  "+traces[k][i].toFixed(3)
    )].join("\n");
  });
}

function spectrum() {
  const f = frame("heat"), {ctx,w,h} = f;
  axes(f,0,2048);
  const bins = data.spectra[$("spectrum").value];
  const buffer = document.createElement("canvas");
  buffer.width = bins.length;
  buffer.height = bins[0].length;
  const tmp = buffer.getContext("2d");
  const img = tmp.createImageData(buffer.width,buffer.height);
  bins.forEach((frame,i) => frame.forEach((db,j) => {
    img.data.set([...color(db),255], ((64-j)*buffer.width+i)*4);
  }));
  tmp.putImageData(img,0,0);
  ctx.drawImage(buffer,.5,.5,128,64,left,top,w,h);
  hover(f, (u,v) => {
    const i = Math.round(u*128), j = Math.round((1-v)*64);
    return (i/64).toFixed(3)+" s · "+j*8+" Hz\n"+bins[i][j].toFixed(2)+" dB";
  });
}

function wave() {
  if (!data || $("analysis").hidden) return;
  const size = +$("zoom").value*fs;
  const offset = $("offset");
  offset.max = 2048-size;
  offset.disabled = size===2048;
  const start = +offset.value, end = start+size;
  $("window").textContent = (start/fs).toFixed(3)+" – "+(end/fs).toFixed(3)+" s";
  const keys = ["raw","clean","output"].filter(k => $(k).ariaPressed==="true");
  lines("waveform", keys, start, end);
  lines("residual", ["residual"], start, end);
}

export function draw(preview) {
  data = preview;
  if (data && !$("analysis").hidden) {
    wave();
    spectrum();
  }
}
$("offset").value = 0;
$("offset").oninput = wave;
$("zoom").onchange = wave;
$("spectrum").onchange = spectrum;
for (const k of ["raw","clean","output"]) {
  $(k).onclick = () => {
    if ($(k).ariaPressed==="true" && document.querySelectorAll(".legend [aria-pressed=true]").length===1) return;
    $(k).ariaPressed = $(k).ariaPressed!=="true";
    wave();
  };
}
new ResizeObserver(() => draw(data)).observe($("waveform"));
