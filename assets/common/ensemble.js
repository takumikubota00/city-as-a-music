/* ==================================================================
   通りごとの合奏（アンサンブル）— 機械音の編成

   要素ひとつひとつを1つの音符として、合成した楽器で鳴らします。
   どの楽器も **枠の左端で立ち上がり、枠の間じゅう同じ大きさで鳴り続け、
   右端でぴたりと消える** 持続音です（歩く速さでは1音が 0.2〜3 秒と長いので、
   減衰する音や一瞬のパルスでは、光っている間に音が消えてしまうため）。

   通りの違い（入れ替えたときに一番はっきり分かるところ）
     本郷 …… なめらかに伸びるアナログ風の音（サイン・三角・オルガン）
     銀座 …… 細かく刻まれる電子音（のこぎり・矩形を 1/16 で点滅させる。ネオンの明滅）

   要素の違い（音域と音色で分ける）
     街路樹 item1 …… 高い音域の旋律        本郷 = 三角波のリード / 銀座 = スーパーソウ（刻み）
     看板   item2 …… 真ん中の音域の和音    本郷 = オルガン       / 銀座 = 5度の矩形和音（刻み）
     電柱   item3 …… 低い音域のベース      本郷 = 丸いベース     / 銀座 = アシッドベース（刻み）
   ================================================================== */
(function(){
"use strict";

const mtof = m => 440 * Math.pow(2, (m - 69) / 12);

/* 1音ぶんの入れ物。amp が枠の頭で立ち上がり、右端で必ず 0 になる */
function shell(ctx, dest, gain, T, len){
  const out = ctx.createGain(); out.gain.value = gain; out.connect(dest);
  const amp = ctx.createGain(); amp.connect(out);
  const end = T + len, atk = Math.min(0.008, len * 0.2), rel = Math.min(0.025, len * 0.25);
  amp.gain.setValueAtTime(0, T);
  amp.gain.linearRampToValueAtTime(1, T + atk);
  amp.gain.setValueAtTime(1, end - rel);
  amp.gain.linearRampToValueAtTime(0, end);
  const srcs = [];
  return {
    ctx, T, end, len, amp, srcs,
    osc(type, freq, detune){
      const o = ctx.createOscillator(); o.type = type; o.frequency.value = freq;
      if (detune) o.detune.value = detune;
      srcs.push(o); return o;
    },
    gain(v){ const g = ctx.createGain(); g.gain.value = v; return g; },
    filter(type, f, q){
      const b = ctx.createBiquadFilter(); b.type = type; b.frequency.value = f; if (q) b.Q.value = q; return b;
    },
    handle(){
      for (const s of srcs){ s.start(T); s.stop(end + 0.03); }
      return {
        end,
        stop(){ for (const s of srcs){ try{ s.stop(); }catch(_){} } },
        fade(at){
          try{
            amp.gain.cancelScheduledValues(at);
            amp.gain.setValueAtTime(amp.gain.value, at);
            amp.gain.linearRampToValueAtTime(0, at + 0.04);
            for (const s of srcs) s.stop(at + 0.06);
          }catch(_){}
        },
        disconnect(){ try{ out.disconnect(); }catch(_){} },
        set onended(fn){ srcs[0].onended = () => { try{ out.disconnect(); }catch(_){} fn && fn(); }; }
      };
    }
  };
}

/* 枠の頭から 1/rate 秒ごとに音を点滅させる（銀座の刻み）。
   いつも「点いた状態」から始まり、枠の中では途切れずに刻み続ける */
function chop(v, node, rate, duty){
  const g = v.gain(1), step = 1 / rate, on = step * duty, r = 0.004;
  g.gain.setValueAtTime(1, v.T);
  for (let t = v.T; t < v.end; t += step){
    g.gain.setValueAtTime(1, t);
    g.gain.setValueAtTime(1, Math.min(v.end, t + on - r));
    g.gain.linearRampToValueAtTime(0.18, Math.min(v.end, t + on));
    g.gain.setValueAtTime(0.18, Math.min(v.end, t + step - r));
    g.gain.linearRampToValueAtTime(1, Math.min(v.end, t + step));
  }
  node.connect(g);
  return g;
}

const INSTRUMENTS = {
  /* ---------------- 本郷：なめらかに伸びる ---------------- */
  hLead(v, f, vel){                    // 街路樹：三角波のリード（少し遅れてビブラート）
    const lp = v.filter("lowpass", Math.min(6000, f * 4), 0.7), g = v.gain(vel);
    const o1 = v.osc("triangle", f), o2 = v.osc("sine", f * 2), g2 = v.gain(0.25);
    const lfo = v.osc("sine", 5.4), dep = v.gain(0);
    lfo.connect(dep); dep.connect(o1.frequency); dep.connect(o2.frequency);
    dep.gain.setValueAtTime(0, v.T); dep.gain.linearRampToValueAtTime(f * 0.008, v.T + 0.3);
    o1.connect(lp); o2.connect(g2); g2.connect(lp); lp.connect(g); g.connect(v.amp);
  },
  hOrgan(v, f, vel){                   // 看板：電子オルガン（倍音のサイン波＋明るい矩形波＋ゆるい揺れ）
    const g = v.gain(vel * 0.8), trem = v.gain(1);
    [[1, 1], [2, 0.55], [3, 0.35], [4, 0.2], [6, 0.08]].forEach(([k, a]) => {
      const o = v.osc("sine", f * k), ga = v.gain(a); o.connect(ga); ga.connect(trem);
    });
    // 矩形波を足して、サイン波だけの柔らかい音より輪郭をはっきりさせる（小さなスピーカーでも聞こえる）
    const sq = v.osc("square", f * 2), lp = v.filter("lowpass", Math.min(5000, f * 6), 1), sg = v.gain(0.35);
    sq.connect(lp); lp.connect(sg); sg.connect(trem);
    const lfo = v.osc("sine", 6.2), ld = v.gain(0.12); lfo.connect(ld); ld.connect(trem.gain);
    trem.connect(g); g.connect(v.amp);
  },
  hBass(v, f, vel){                    // 電柱：丸いベース（小さなスピーカーでも聞こえるよう倍音を少し残す）
    const lp = v.filter("lowpass", Math.min(2000, f * 6), 0.9), g = v.gain(vel);
    v.osc("sine", f).connect(g);
    const sq = v.osc("square", f), sg = v.gain(0.35); sq.connect(lp); lp.connect(sg); sg.connect(g);
    const sub = v.osc("sine", f / 2), bg = v.gain(0.4); sub.connect(bg); bg.connect(g);
    g.connect(v.amp);
  },

  /* ---------------- 銀座：細かく刻む電子音 ---------------- */
  gLead(v, f, vel){                    // 街路樹：スーパーソウ（1/16 で刻む）
    const lp = v.filter("lowpass", Math.min(9000, f * 5), 1.2), mix = v.gain(0.4);
    [-14, -5, 5, 14].forEach(c => v.osc("sawtooth", f, c).connect(mix));
    mix.connect(lp);
    const g = v.gain(vel); chop(v, lp, 8, 0.6).connect(g); g.connect(v.amp);
  },
  gStab(v, f, vel){                    // 看板：5度の矩形和音（1/16 で刻む）
    const bp = v.filter("lowpass", Math.min(7000, f * 4), 4), mix = v.gain(0.45);
    v.osc("square", f).connect(mix); v.osc("square", f * 1.4983).connect(mix);
    v.osc("square", f * 2, 6).connect(mix);
    mix.connect(bp);
    const g = v.gain(vel * 0.75); chop(v, bp, 6, 0.55).connect(g); g.connect(v.amp);
  },
  gBass(v, f, vel){                    // 電柱：アシッドベース（共振フィルタが動く＋速い刻み）
    const lp = v.filter("lowpass", f * 3, 12), g = v.gain(vel);
    v.osc("sawtooth", f).connect(lp);
    const lfo = v.osc("sine", 3), ld = v.gain(f * 2.5); lfo.connect(ld); ld.connect(lp.frequency);
    chop(v, lp, 12, 0.5).connect(g); g.connect(v.amp);
  }
};

/* 重ねすぎると濁るもの（index.html 側で同時発音数を絞る） */
const SUSTAINED = { hLead:true, hOrgan:true, hBass:true, gLead:true, gStab:true, gBass:true };

function play(ctx, dest, name, midi, vel, T, len, gain){
  const fn = INSTRUMENTS[name] || INSTRUMENTS.hLead;
  const v = shell(ctx, dest, gain == null ? 0.5 : gain, T, len);
  fn(v, mtof(midi), Math.max(0.05, Math.min(1, vel)));
  return v.handle();
}

window.Ensemble = { play, INSTRUMENTS, SUSTAINED, mtof };
})();
