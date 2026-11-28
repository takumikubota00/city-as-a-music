#!/usr/bin/env python3
"""
背景画像から建物の外形（空との境目＝スカイライン）を検出し、
assets/common/buildings.js に書き出す

    python3 tools/make_buildings.py assets

  1. 輪郭の多いところ（窓・壁の継ぎ目）と、空より暗いところを「建物」とみなす
  2. 上から見ていって、そこから地面までの大半が建物である最初の高さを外形とする
     （雲のかたまりで止まらないようにするため）
  3. 街路樹・看板・電柱の切り抜きが重なる列は、左右の外形からつなぐ
  4. 細い突起（アンテナ・電線）と細い切れこみをならす
  5. 外形が大きく段差になる所で区切って、建物1棟ずつに分ける

建物の外形の音は背景の音（building/*_music_bg.mp3）に入っているので、
ここで作るのはハイライト用の形だけです。赤い線が通っている建物の外形が光ります。
検出がおかしいところは、DARK（空より暗いとみなす明るさ）や STEP を調整してください。
"""
import sys, os, glob, json
import numpy as np
from PIL import Image
from scipy import ndimage

Image.MAX_IMAGE_PIXELS = None
GROUND = 0.835                       # 画像の中の道路線の高さ（CONFIG.view.groundLine）
DARK   = {"hongo": 120, "ginza": 150, "_": 135}   # これより暗い画素は空ではない
EDGE   = 60       # 輪郭とみなす明るさの勾配
STEP   = 22       # 外形がこの px 以上いっきに変わる所で、建物を区切る
MIN_W  = 70       # これより細い建物は隣にまとめる（px）


def skyline(bg_path, cut_paths):
    a = np.asarray(Image.open(bg_path).convert("RGB")).astype(float)
    H, W, _ = a.shape
    place = os.path.basename(bg_path).split("_")[0]
    ground = int(GROUND * H)

    occ = np.zeros((H, W), bool)
    for p in cut_paths:
        al = np.asarray(Image.open(p).convert("RGBA"))[:, :, 3] > 40
        if al.shape == occ.shape:
            occ |= al
    occ = ndimage.binary_dilation(occ, iterations=6)

    g = ndimage.gaussian_filter(a.mean(2), 1.2)
    E = (np.hypot(ndimage.sobel(g, 1), ndimage.sobel(g, 0)) > EDGE).astype(float)
    E[occ] = 0
    E[:8] = 0
    D = ndimage.uniform_filter(E, (21, 21))
    gray = ndimage.uniform_filter(a.mean(2), 9)
    st0 = ((D > 0.08) | (gray < DARK.get(place, DARK["_"]))) & ~occ
    st0[:8] = False
    st = st0 | occ
    st[ground:] = True
    c = np.cumsum(st[::-1], axis=0)[::-1]
    rows = np.arange(H)[:, None]
    frac = (c - c[ground]) / np.maximum(1, ground - rows)
    ok = st0 & (frac > 0.7)
    ok[ground:] = True
    y = np.argmax(ok, axis=0).astype(float)

    yi = y.astype(int)
    unk = np.array([occ[max(0, yi[x] - 14):yi[x] + 3, x].any() for x in range(W)])
    xs = np.arange(W)
    if (~unk).any():
        y = np.interp(xs, xs[~unk], y[~unk])
    h = ground - y
    h = ndimage.grey_closing(h, size=61)
    h = ndimage.grey_opening(h, size=41)
    h = ndimage.median_filter(h, size=15, mode="nearest")
    return ground - h, W, H


def rdp(pts, eps):
    if len(pts) < 3:
        return pts
    a, b = np.array(pts[0], float), np.array(pts[-1], float)
    d = b - a
    n = np.hypot(*d) or 1.0
    dist = [abs(d[0] * (p[1] - a[1]) - d[1] * (p[0] - a[0])) / n for p in pts[1:-1]]
    i = int(np.argmax(dist)) + 1
    if dist[i - 1] > eps:
        return rdp(pts[:i + 1], eps)[:-1] + rdp(pts[i:], eps)
    return [pts[0], pts[-1]]


def split(ys, W):
    cuts = [0]
    for x in range(1, W):
        if abs(ys[x] - ys[x - 1]) >= STEP or abs(ys[min(W - 1, x + 4)] - ys[max(0, x - 4)]) >= STEP * 2:
            if x - cuts[-1] > 6:
                cuts.append(x)
    cuts.append(W)
    segs = [[cuts[i], cuts[i + 1]] for i in range(len(cuts) - 1)]
    # 細すぎる区間は、高さの近いほうの隣へまとめる
    changed = True
    while changed and len(segs) > 1:
        changed = False
        for i, (x0, x1) in enumerate(segs):
            if x1 - x0 >= MIN_W:
                continue
            top = ys[x0:x1].min()
            cand = []
            if i > 0:
                cand.append((abs(ys[segs[i - 1][0]:segs[i - 1][1]].min() - top), i - 1))
            if i < len(segs) - 1:
                cand.append((abs(ys[segs[i + 1][0]:segs[i + 1][1]].min() - top), i + 1))
            j = min(cand)[1]
            lo, hi = min(i, j), max(i, j)
            segs[lo] = [segs[lo][0], segs[hi][1]]
            del segs[hi]
            changed = True
            break
    return segs


def build(folder):
    data = {"canvas": {}, "places": {}}
    bgs = [p for p in glob.glob(os.path.join(folder, "**", "*_background.jpg"), recursive=True)
           if os.sep + "light" + os.sep not in p]
    for bg in sorted(bgs):
        place = os.path.basename(bg).split("_")[0]
        cuts = [p for p in glob.glob(os.path.join(folder, "**", f"{place}_item*_overlay_cut.webp"),
                                     recursive=True) if os.sep + "light" + os.sep not in p]
        ys, W, H = skyline(bg, cuts)
        data["canvas"][place] = [W, H]
        out = []
        for x0, x1 in split(ys, W):
            pts = [[x, int(round(ys[x]))] for x in range(x0, x1)] + [[x1, int(round(ys[x1 - 1]))]]
            pts = rdp(pts, 1.5)
            out.append({"x": int(x0), "w": int(x1 - x0), "top": int(ys[x0:x1].min()), "pts": pts})
        data["places"][place] = out
        print(f"  {place}: 建物 {len(out)} 棟")
    os.makedirs(os.path.join(folder, "common"), exist_ok=True)
    with open(os.path.join(folder, "common", "buildings.js"), "w") as f:
        f.write("window.BUILDINGS=" + json.dumps(data, separators=(",", ":")) + ";\n")
    print("一覧   buildings.js")
    return data


if __name__ == "__main__":
    build(sys.argv[1] if len(sys.argv) > 1 else "assets")
