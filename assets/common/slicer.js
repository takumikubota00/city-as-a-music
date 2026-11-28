/* ==================================================================
   音を「粒」に切り分ける

   要素ごとの mp3 は、画像の要素の位置とは無関係のタイミングで作られているので、
   そのまま流すと、光っている要素と鳴っている音が対応しません。
   そこで mp3 を、音の立ち上がり（オンセット）ごとの「粒」に切り分けます。
   切り分けた粒は index.html 側で、要素の枠の左端で鳴らしはじめ、
   右端で止めます。つまり 音の長さ = 枠の横幅 になります。

     1. 10 ms ごとにスペクトルの増え方（spectral flux）を測り、山をオンセットとする
     2. 間隔が gap 秒より短いオンセットは、ひとつながりの粒にまとめる
        （トレモロや連打を1つの要素として扱うため）
     3. 粒の終わりは、次の粒の頭か maxLen 秒の早いほう。
        さらに、ピークから floorDb 下がったところより後ろの無音は切り落とす
   ================================================================== */
(function(){
"use strict";

function fft(re, im){
  const n = re.length;
  for (let i = 1, j = 0; i < n; i++){
    let bit = n >> 1;
    for (; j & bit; bit >>= 1) j ^= bit;
    j ^= bit;
    if (i < j){ let t = re[i]; re[i] = re[j]; re[j] = t; t = im[i]; im[i] = im[j]; im[j] = t; }
  }
  for (let len = 2; len <= n; len <<= 1){
    const a = -2 * Math.PI / len, wr = Math.cos(a), wi = Math.sin(a), h = len >> 1;
    for (let i = 0; i < n; i += len){
      let cr = 1, ci = 0;
      for (let k = 0; k < h; k++){
        const p = i + k, q = p + h;
        const tr = re[q] * cr - im[q] * ci, ti = re[q] * ci + im[q] * cr;
        re[q] = re[p] - tr; im[q] = im[p] - ti; re[p] += tr; im[p] += ti;
        const nr = cr * wr - ci * wi; ci = cr * wi + ci * wr; cr = nr;
      }
    }
  }
}

function mono(buffer){
  const n = buffer.length, ch = buffer.numberOfChannels, out = new Float32Array(n);
  for (let c = 0; c < ch; c++){
    const d = buffer.getChannelData(c);
    for (let i = 0; i < n; i++) out[i] += d[i] / ch;
  }
  return out;
}

const DEFAULTS = { gap:0.3, threshold:0.15, minDist:0.08, maxLen:4, floorDb:45, preRoll:0.003 };

/* AudioBuffer → [{ start, end }]（秒） */
function segments(buffer, opts){
  const o = Object.assign({}, DEFAULTS, opts || {});
  const x = mono(buffer), sr = buffer.sampleRate;
  const hop = Math.round(sr * 0.01), N = 1024, H = N >> 1;
  const frames = Math.floor(x.length / hop);
  const win = new Float32Array(N);
  for (let i = 0; i < N; i++) win[i] = 0.5 - 0.5 * Math.cos(2 * Math.PI * i / N);

  const flux = new Float32Array(frames), db = new Float32Array(frames);
  const re = new Float64Array(N), im = new Float64Array(N);
  let prev = new Float32Array(H + 1), cur = new Float32Array(H + 1);
  for (let f = 0; f < frames; f++){
    const s = f * hop;
    let e = 0;
    for (let i = 0; i < hop && s + i < x.length; i++) e += x[s + i] * x[s + i];
    db[f] = 10 * Math.log10(e / hop + 1e-12);
    for (let i = 0; i < N; i++){ const v = x[s + i] || 0; re[i] = v * win[i]; im[i] = 0; }
    fft(re, im);
    let sum = 0;
    for (let k = 0; k <= H; k++){
      cur[k] = Math.log1p(10 * Math.hypot(re[k], im[k]));
      const d = cur[k] - prev[k]; if (d > 0) sum += d;
    }
    flux[f] = f ? sum : 0;
    const t = prev; prev = cur; cur = t;
  }

  let max = 0;
  for (let f = 0; f < frames; f++) if (flux[f] > max) max = flux[f];
  if (max <= 0) return [];
  const thr = o.threshold * max, dist = Math.max(1, Math.round(o.minDist * 100));
  const onsets = [];
  for (let f = 1; f < frames - 1; f++){
    if (flux[f] < thr || flux[f] < flux[f - 1] || flux[f] < flux[f + 1]) continue;
    const last = onsets[onsets.length - 1];
    if (last != null && f - last < dist){
      if (flux[f] > flux[last]) onsets[onsets.length - 1] = f;
      continue;
    }
    onsets.push(f);
  }

  const groups = [];
  for (const f of onsets){
    const g = groups[groups.length - 1];
    if (g && (f - g.last) / 100 < o.gap) g.last = f;
    else groups.push({ first:f, last:f });
  }

  const dur = x.length / sr, out = [];
  /* 10 ms 刻みの山は、実際の立ち上がりより 20〜30 ms 遅れて出るので、
     波形を1サンプルずつ見て、最初に大きく振れた点まで頭を詰める */
  const refine = t => {
    const a = Math.max(0, Math.floor((t - 0.04) * sr)), b = Math.min(x.length, Math.floor((t + 0.3) * sr));
    let pk = 0;
    for (let i = a; i < b; i++){ const v = Math.abs(x[i]); if (v > pk) pk = v; }
    // 前の音がまだ鳴っている（窓の頭からすでに大きい）ときは、平均的な遅れぶんだけ戻す
    let pre = 0;
    for (let i = a; i < Math.min(b, a + Math.round(sr * 0.005)); i++) pre = Math.max(pre, Math.abs(x[i]));
    if (pre > pk * 0.1) return Math.max(0, t - 0.02);
    for (let i = a; i < b; i++) if (Math.abs(x[i]) > pk * 0.1) return i / sr;
    return t;
  };

  for (const g of groups) g.t = refine(g.first / 100);
  groups.forEach((g, i) => {
    const start = Math.max(0, g.t - o.preRoll);
    const next = groups[i + 1] ? groups[i + 1].t - o.preRoll : dur;
    let end = Math.min(next, start + o.maxLen, dur);
    const f0 = Math.floor(start * 100), f1 = Math.min(frames, Math.ceil(end * 100));
    let peak = -Infinity;
    for (let f = f0; f < f1; f++) if (db[f] > peak) peak = db[f];
    let lastLoud = f0;
    for (let f = f0; f < f1; f++) if (db[f] > peak - o.floorDb) lastLoud = f;
    end = Math.min(end, (lastLoud + 5) / 100);
    if (end - start > 0.03) out.push({ start, end });
  });
  return out;
}

window.Slicer = { segments, DEFAULTS };
})();
