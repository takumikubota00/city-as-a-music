#!/usr/bin/env python3
"""
速度ちがいの音源をまとめて作る

GarageBand から書き出した「歩く」用の mp3 から、自転車用（2倍速）と
車用（4倍速）を作ります。ffmpeg の atempo を使うので **音程は変わりません**。

    python3 tools/make_speeds.py assets

  assets/hongo_music_bg.mp3          ← 元（速度の名前なし）でも
  assets/hongo_music_bg_walk.mp3     ← すでに _walk が付いていても、どちらでも可
        ↓
  assets/hongo_music_bg_walk.mp3
  assets/hongo_music_bg_bike.mp3
  assets/hongo_music_bg_car.mp3

きれいに仕上げたいときは、GarageBand 側でテンポを 2 倍・4 倍にして
書き出し直したものを、同じ名前で上書きしてください。
打ち込み（MIDI）の音はそのほうが確実にきれいです。
"""
import sys, os, glob, re, shutil, subprocess

SPEEDS = {"walk": 1.0, "bike": 2.0, "car": 4.0}


def atempo_chain(rate):
    """atempo は 0.5〜2.0 しか受け付けないので、必要なら重ねる"""
    parts, r = [], rate
    while r > 2.0 + 1e-9:
        parts.append("atempo=2.0"); r /= 2.0
    while r < 0.5 - 1e-9:
        parts.append("atempo=0.5"); r *= 2.0
    parts.append(f"atempo={r:.6f}")
    return ",".join(parts)


def main(folder):
    if not shutil.which("ffmpeg"):
        print("ffmpeg が見つかりません。 https://ffmpeg.org からインストールしてください。")
        return 1

    known = "|".join(SPEEDS)
    bases = {}
    for p in sorted(glob.glob(os.path.join(folder, "**", "*.mp3"), recursive=True)):
        name = os.path.basename(p)[:-4]
        m = re.match(rf"^(.*)_({known})$", name)
        base, sp = (m.group(1), m.group(2)) if m else (name, None)
        if sp in (None, "walk"):
            bases[base] = p

    if not bases:
        print("元になる mp3 が見つかりません。"); return 1

    for base, srcfile in bases.items():
        for sp, rate in SPEEDS.items():
            out = os.path.join(os.path.dirname(srcfile), f"{os.path.basename(base)}_{sp}.mp3")
            if rate == 1.0 and os.path.abspath(srcfile) != os.path.abspath(out):
                shutil.copy2(srcfile, out)
            elif rate != 1.0:
                subprocess.run(["ffmpeg", "-v", "error", "-y", "-i", srcfile,
                                "-map", "0:a", "-vn",
                                "-filter:a", atempo_chain(rate),
                                "-codec:a", "libmp3lame", "-b:a", "128k", out], check=True)
            print(f"  {os.path.basename(out):42s} ×{rate:g}")
    print("\n速度の名前つきファイルができました。"
          "\n速度なしの元ファイル（…_music_bg.mp3 など）は消してかまいません。")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1] if len(sys.argv) > 1 else "assets"))
