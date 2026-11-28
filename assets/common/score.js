/* score.csv is exported for an 84-second walk. Store time as a fraction of a lap. */
const StreetScore = (() => {
  const tracks = new Map();
  const parts = {
    item1: { // Airy reed, with an octave overtone to carry the melody.
      partials:[0, 0.75, 1, 0.15, 0.45, 0, 0.16], color:"#86e7af",
      attack:0.018, decay:0.11, sustain:0.31, peak:0.41, pan:-0.24
    },
    item2: { // Bright mallet attack with a quieter ringing body.
      partials:[0, 1, 0.18, 0.12, 0.82, 0, 0.3, 0, 0.55], color:"#ffcb70",
      attack:0.004, decay:0.16, sustain:0.25, peak:0.62, pan:0.28
    },
    item3: { // Rounded bass with enough harmonics to register on small speakers.
      partials:[0, 1, 0.58, 0.42, 0.18, 0.12], color:"#a9bbff",
      attack:0.007, decay:0.09, sustain:0.36, peak:0.50, pan:0
    }
  };

  // Retain the written fundamental and give each part a distinct overtone pattern.
  const waves = new WeakMap();
  function waveFor(ctx, key){
    if (!waves.has(ctx)) waves.set(ctx, new Map());
    const bank = waves.get(ctx);
    if (!bank.has(key)){
      const harmonics = Float32Array.from(parts[key].partials);
      bank.set(key, ctx.createPeriodicWave(new Float32Array(harmonics.length), harmonics));
    }
    return bank.get(key);
  }

  async function load(){
    const response = await fetch("score/score.csv");
    if (!response.ok) throw new Error("score/score.csv");
    const [header, ...rows] = (await response.text()).trim().split(/\r?\n/);
    const fields = header.split(",");
    const columns = ["通り","要素","開始(秒)","長さ(秒)","MIDIノート","強さ"].map(k => fields.indexOf(k));
    if (columns.includes(-1)) throw new Error("Invalid score header");
    const parsed = new Map();
    for (const row of rows){
      const cells = row.split(",");
      const [place, key, start, duration, pitch, velocity] = columns.map(i => cells[i]);
      const id = key + ":" + place;
      const a = Number(start) / 84, b = a + Number(duration) / 84;
      if (!parts[key] || !(b > a) || !Number.isFinite(+pitch) || !Number.isFinite(+velocity))
        throw new Error("Invalid score note");
      if (!parsed.has(id)) parsed.set(id, []);
      parsed.get(id).push({ a, b, pitch:+pitch, vel:+velocity / 127 });
    }
    if (!parsed.size) throw new Error("Empty score");
    for (const [id, notes] of parsed) tracks.set(id, notes);
  }

  function play(ctx, dest, key, note, when, length){
    const osc = ctx.createOscillator(), amp = ctx.createGain();
    osc.setPeriodicWave(waveFor(ctx, key));
    osc.frequency.value = 440 * 2 ** ((note.pitch - 69) / 12);
    const part = parts[key];
    const attack = Math.min(part.attack, length * 0.2);
    const release = Math.min(0.022, length * 0.2);
    const decay = Math.min(part.decay, length * 0.45);
    amp.gain.setValueAtTime(0, when);
    amp.gain.linearRampToValueAtTime(note.vel * part.peak, when + attack);
    amp.gain.exponentialRampToValueAtTime(Math.max(0.0001, note.vel * part.sustain), when + attack + decay);
    amp.gain.setValueAtTime(note.vel * part.sustain, when + length - release);
    amp.gain.linearRampToValueAtTime(0, when + length);
    osc.connect(amp);
    const output = ctx.createStereoPanner();
    output.pan.value = part.pan;
    amp.connect(output); output.connect(dest);
    osc.start(when); osc.stop(when + length);
    return {
      stop(){ osc.stop(); },
      disconnect(){ output.disconnect(); },
      set onended(fn){ osc.onended = () => { output.disconnect(); fn(); }; }
    };
  }

  function draw(canvas, ids){
    const ctx = canvas.getContext("2d");
    ctx.clearRect(0, 0, canvas.width, canvas.height);
    ids.forEach((id, lane) => {
      ctx.fillStyle = parts[id.split(":")[0]].color;
      for (const n of tracks.get(id) || []){
        const y = lane * 28 + 24 - (n.pitch - 36) * 0.6;
        ctx.fillRect(n.a * canvas.width, y, Math.max(2, (n.b - n.a) * canvas.width), 3);
      }
    });
  }

  return { load, tracks, play, draw };
})();
