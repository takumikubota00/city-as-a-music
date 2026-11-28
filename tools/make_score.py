#!/usr/bin/env python3
"""
画像から譜面を作る

assets/common/elements.js を読み、要素ひとつひとつを「音符」に変換します。

    横の位置   → 音が鳴りはじめる時刻   （赤い線が枠の左端に触れる瞬間）
    枠の横幅   → 音の長さ               （線が枠を通り抜けるまで）
    上端の高さ → 音の高さ               （地面を 0 m として、x m ごとに 1 オクターブ）

画面の枠が光っている時間と、音符の長さが完全に一致します。

    python3 tools/make_score.py assets

  score/
    <通り>_<要素>.mid     レイヤー1本ぶんの MIDI（GarageBand にドラッグ）
    <通り>_all.mid        その通りの3レイヤーをまとめた MIDI
    <通り>_<要素>.csv     同じ内容を数字で
    score.csv             全部まとめた一覧
"""
import sys, os, json, csv, struct

# ---- ここを変えると譜面が変わります ---------------------------------
LOOP  = 84.0      # 1周の長さ（秒）。CONFIG.speeds の walk と合わせる
BPM   = 120       # 1小節 = 2 秒。84 秒 = ちょうど 42 小節
TPQ   = 960
GROUND_LINE = 0.835          # 画像の中で地面が来る高さ（CONFIG.view.groundLine）

# 縮尺の基準：この要素の「上端の地面からの高さ」の中央値を、何メートルとみなすか
CALIBRATION = {
    "hongo": ("item1", 8.0),   # 本郷の街路樹の高さを 8 m と仮定
    "ginza": ("item1", 8.0),   # 銀座の街路樹の高さを 8 m と仮定
}

METERS_PER_OCTAVE = 10.0     # 何メートルで 1 オクターブ上がるか
GROUND_NOTE       = 36       # 地面（0 m）の音。36 = C2
NOTE_RANGE        = (24, 100)
SCALE = [0, 3, 5, 7, 10]     # Cマイナー・ペンタトニック。[] にすると半音階のまま
MIN_DUR = 0.08               # 音の最短の長さ（秒）

# GarageBand に読ませたときの仮の音色（General MIDI の番号）
PROGRAM = {
    ("hongo", "item1"): 12,  ("hongo", "item2"): 9,   ("hongo", "item3"): 45,
    ("ginza", "item1"): 14,  ("ginza", "item2"): 10,  ("ginza", "item3"): 47,
}
NAMES = ["C", "C#", "D", "D#", "E", "F", "F#", "G", "G#", "A", "A#", "B"]
# ---------------------------------------------------------------------


def vlq(n):
    out = [n & 0x7F]; n >>= 7
    while n:
        out.append((n & 0x7F) | 0x80); n >>= 7
    return bytes(reversed(out))


def track_bytes(notes, program=None, name=None, tempo=False):
    spq = 60.0 / BPM
    body = b""
    if name:
        nb = name.encode("utf-8")
        body += b"\x00\xFF\x03" + vlq(len(nb)) + nb
    if tempo:
        body += b"\x00\xFF\x51\x03" + struct.pack(">I", int(60_000_000 / BPM))[1:]
        body += b"\x00\xFF\x58\x04\x04\x02\x18\x08"
    if program is not None:
        body += b"\x00\xC0" + bytes([program])
    # 同じ音程が重なると、先の音の消音が後の音まで消してしまうので、
    # 重なるぶんだけ前の音を短くする
    notes = sorted(notes, key=lambda n: n[0])
    last_end = {}
    fixed = []
    for t, pitch, dur, vel in notes:
        if pitch in last_end and last_end[pitch][0] > t:
            prev_end, j = last_end[pitch]
            fixed[j] = (fixed[j][0], pitch, max(MIN_DUR / 2, t - fixed[j][0] - 0.02), fixed[j][3])
        fixed.append((t, pitch, dur, vel))
        last_end[pitch] = (t + dur, len(fixed) - 1)
    notes = fixed

    ev = []
    for t, pitch, dur, vel in notes:
        ev.append((round(t / spq * TPQ), 0x90, pitch, vel))
        ev.append((round((t + dur) / spq * TPQ), 0x80, pitch, 0))
    ev.sort(key=lambda e: (e[0], e[1]))
    last = 0
    for tick, status, pitch, vel in ev:
        body += vlq(max(0, tick - last)) + bytes([status, pitch, vel])
        last = tick
    body += vlq(0) + b"\xFF\x2F\x00"
    return b"MTrk" + struct.pack(">I", len(body)) + body


def write_midi(path, tracks):
    fmt = 0 if len(tracks) == 1 else 1
    with open(path, "wb") as f:
        f.write(b"MThd" + struct.pack(">IHHH", 6, fmt, len(tracks), TPQ))
        for t in tracks:
            f.write(t)


def quantize(semi):
    if not SCALE:
        return int(round(semi))
    n = int(round(semi))
    for d in range(0, 7):
        for c in (n - d, n + d):
            if (c - GROUND_NOTE) % 12 in SCALE:
                return c
    return n


def bar_beat(t):
    beats = t / (60.0 / BPM)
    return f"{int(beats // 4) + 1}.{int(beats % 4) + 1}.{int(round((beats % 1) * TPQ)):03d}"


def main(folder):
    data = json.loads(open(os.path.join(folder, "common", "elements.js")).read()
                      .split("=", 1)[1].rstrip(";\n"))
    out = os.path.join(os.path.dirname(folder.rstrip("/")) or ".", "score")
    os.makedirs(out, exist_ok=True)

    all_rows = []
    print("縮尺の見積もり")
    for place, groups in sorted(data["places"].items()):
        cw, ch = data["canvas"][place]
        ground = GROUND_LINE * ch

        ref_item, ref_m = CALIBRATION.get(place, (sorted(groups)[0], 8.0))
        tops = sorted(ground - b[1] for b in groups[ref_item])
        ref_px = tops[len(tops) // 2]
        mpp = ref_m / ref_px
        print(f"  {place:6s}: {ref_item} の上端 中央値 {ref_px:.0f}px = {ref_m} m "
              f"→ 1px = {mpp:.4f} m   画面の天井 = 地上 {ground * mpp:.1f} m")

        place_tracks, place_rows = [], []
        for item in sorted(groups):
            boxes = sorted(groups[item], key=lambda b: b[0])
            notes, rows = [], []
            for i, (x, y, w, h) in enumerate(boxes, 1):
                t0  = x / cw * LOOP
                dur = max(MIN_DUR, w / cw * LOOP)
                m   = (ground - y) * mpp                       # 上端の地上高（m）
                semi = GROUND_NOTE + m / METERS_PER_OCTAVE * 12
                pitch = max(NOTE_RANGE[0], min(NOTE_RANGE[1], quantize(semi)))
                vel = max(50, min(120, int(50 + h / ch * 260)))
                notes.append((t0, pitch, dur, vel))
                rows.append([place, item, i, x, y, w, h,
                             f"{t0:.3f}", f"{dur:.3f}", bar_beat(t0),
                             f"{m:.2f}", f"{semi:.2f}", pitch,
                             f"{NAMES[pitch % 12]}{pitch // 12 - 1}", vel])
            with open(os.path.join(out, f"{place}_{item}.csv"), "w", newline="") as f:
                wr = csv.writer(f); wr.writerow(HEAD); wr.writerows(rows)
            write_midi(os.path.join(out, f"{place}_{item}.mid"),
                       [track_bytes(notes, PROGRAM.get((place, item)),
                                    f"{place} {item}", tempo=True)])
            place_tracks.append(track_bytes(notes, PROGRAM.get((place, item)),
                                            f"{place} {item}",
                                            tempo=(len(place_tracks) == 0)))
            place_rows += rows
            print(f"    {place}_{item}: {len(notes):3d} 音  "
                  f"長さ {min(n[2] for n in notes):.2f}〜{max(n[2] for n in notes):.2f} 秒  "
                  f"音域 {min(n[1] for n in notes)}〜{max(n[1] for n in notes)}")
        write_midi(os.path.join(out, f"{place}_all.mid"), place_tracks)
        all_rows += place_rows

    with open(os.path.join(out, "score.csv"), "w", newline="") as f:
        wr = csv.writer(f); wr.writerow(HEAD); wr.writerows(all_rows)
    print(f"\n  score.csv  {len(all_rows)} 行")
    print(f"  テンポ {BPM} / 4拍子 → 1小節 {240/BPM:.1f} 秒、{LOOP:g} 秒 = {LOOP/(240/BPM):g} 小節ちょうど")


HEAD = ["通り", "要素", "番号", "x(px)", "y(px)", "幅(px)", "高さ(px)",
        "開始(秒)", "長さ(秒)", f"小節.拍.tick", "地上高(m)", "音高(連続)",
        "MIDIノート", "音名", "強さ"]

if __name__ == "__main__":
    sys.exit(main(sys.argv[1] if len(sys.argv) > 1 else "assets"))
