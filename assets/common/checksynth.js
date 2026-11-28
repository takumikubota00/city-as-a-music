/* ==================================================================
   確認モード用の合成音（check.html）

   要素の種類ごとに、聞き分けやすい音を1つずつ決めています。
   どれも「枠の左端で鳴りはじめ、右端でぴたりと消える」ので、
   光っている枠と鳴っている音が対応しているかを耳で確かめられます。
   高い要素ほど高い音になります（hgt = 上端の地上高 / 画像の高さ）。

     bg     建物の外形  低い持続音（サイン波＋三角波）
     item1  街路樹      木琴（短い打音を細かくくり返す）
     item2  看板        電子音「ピピピ」（矩形波を刻む）
     item3  電柱        ブザー「ブー」（のこぎり波を帯域フィルタに通す）
   ================================================================== */
(function(){
"use strict";

const TYPES = {
  bg:    { lo:65,  hi:260,  gain:0.32 },
  item1: { lo:330, hi:990,  gain:0.50 },
  item2: { lo:1100,hi:2400, gain:0.38 },
  item3: { lo:90,  hi:200,  gain:0.40 }
};

function play(ctx, dest, kind, hgt, T, len){
  const t = TYPES[kind] || TYPES.item1;
  const h = Math.max(0, Math.min(1, (hgt || 0) / 0.8));
  const f = t.lo * Math.pow(t.hi / t.lo, h);
  const end = T + len;
  const out = ctx.createGain(); out.gain.value = t.gain; out.connect(dest);
  const env = ctx.createGain(); env.connect(out);
  const oscs = [];
  const osc = (type, freq) => {
    const o = ctx.createOscillator(); o.type = type; o.frequency.value = freq;
    oscs.push(o); return o;
  };
  const rel = Math.min(0.05, len * 0.3);

  if (kind === "bg"){
    const lp = ctx.createBiquadFilter(); lp.type = "lowpass"; lp.frequency.value = 900; lp.connect(env);
    osc("sine", f).connect(lp);
    const o2 = osc("triangle", f * 2.003); const g2 = ctx.createGain(); g2.gain.value = 0.35;
    o2.connect(g2); g2.connect(lp);
    env.gain.setValueAtTime(0, T);
    env.gain.linearRampToValueAtTime(1, T + Math.min(0.04, len * 0.3));
    env.gain.setValueAtTime(1, end - rel);
    env.gain.linearRampToValueAtTime(0, end);
  } else if (kind === "item1"){
    osc("sine", f).connect(env);
    const o2 = osc("sine", f * 3.98); const g2 = ctx.createGain(); g2.gain.value = 0.25;
    o2.connect(g2); g2.connect(env);
    // 0.16 秒ごとに打ち直す木琴
    const step = 0.16;
    env.gain.setValueAtTime(0, T);
    for (let s = T; s < end - 0.02; s += step){
      env.gain.setValueAtTime(0, s);
      env.gain.linearRampToValueAtTime(1, s + 0.004);
      env.gain.setTargetAtTime(0.05, s + 0.004, 0.05);
    }
    env.gain.setValueAtTime(0, end);
  } else if (kind === "item2"){
    const lp = ctx.createBiquadFilter(); lp.type = "lowpass"; lp.frequency.value = 4000; lp.connect(env);
    osc("square", f).connect(lp);
    // 0.07 秒鳴って 0.04 秒休む「ピピピ」
    env.gain.setValueAtTime(0, T);
    for (let s = T; s < end - 0.01; s += 0.11){
      env.gain.setValueAtTime(1, s);
      env.gain.setValueAtTime(0, Math.min(s + 0.07, end));
    }
    env.gain.setValueAtTime(0, end);
  } else {
    const bp = ctx.createBiquadFilter(); bp.type = "bandpass"; bp.frequency.value = 900; bp.Q.value = 1.2;
    bp.connect(env);
    osc("sawtooth", f).connect(bp);
    osc("sawtooth", f * 1.01).connect(bp);
    env.gain.setValueAtTime(0, T);
    env.gain.linearRampToValueAtTime(1, T + 0.005);
    env.gain.setValueAtTime(1, end - rel);
    env.gain.linearRampToValueAtTime(0, end);
  }

  for (const o of oscs){ o.start(T); o.stop(end + 0.02); }
  return {
    stop(){ for (const o of oscs){ try{ o.stop(); }catch(_){} } },
    disconnect(){ try{ out.disconnect(); }catch(_){} },
    set onended(fn){ oscs[0].onended = () => { try{ out.disconnect(); }catch(_){} fn && fn(); }; }
  };
}

window.CheckSynth = { play, TYPES };
})();
