#!/usr/bin/env python3
"""
素材の下ごしらえ

  1. 背景  …… まわりの白い余白を切り落とし、高さを CANVAS_H にそろえる
  2. 下端  …… 写真の下端に残った白いギザギザを、その列の路面の色で埋める
  3. 道路線…… 街路樹・電柱のマスクの下端から、画像の中での道路線の高さを測る
  4. 余白  …… 上下に余白を足して、道路線が来る割合を全部の通りでそろえる
               足した部分は路面の色を引き伸ばしてぼかすので、道が続いて見える
  5. 位置  …… 切り抜き画像を、その通りの白マスク（＝背景での正しい位置）と
               1つずつ対応させて、縦のずれを測って直す
  6. 透明  …… 重ね画像の、外周とつながった白を透明にする
  7. patch …… 白マスクの範囲を「背景そのものの画素」で埋めた差し替え画像を作る
  8. mp3   …… 名前の頭についた数字を外し、128 kbps に揃えて取り込む
               （音は軽量版を作らず1つだけ持つ）
  9. light/…… 半分の解像度の一式
 10. elements.js …… 要素ひとつひとつの位置と大きさ。
                       赤いラインに触れた要素を光らせるのに使う
                       （file:// でも読めるよう .json ではなく .js で書き出す）
  最後に、index.html の CONFIG にそのまま書ける数値を表示する

使い方:
    pip install pillow numpy scipy
    python3 tools/prepare_assets.py <素材フォルダ> <出力フォルダ>
"""
import sys, os, glob, shutil, re, json
import numpy as np
from PIL import Image, ImageFilter
from scipy import ndimage

Image.MAX_IMAGE_PIXELS = None
CANVAS_H = 856     # そろえる基準の高さ（横幅は通りごとに違ってよい）
TOL      = 8       # 255 からこの範囲を「白」とみなす
GROW     = 4       # マスクを何 px 太らせるか
WEBP_Q   = 90


# ---------------------------------------------------------------- 小道具
def shape_mask(path_or_img, tol=TOL):
    im = Image.open(path_or_img).convert("RGB") if isinstance(path_or_img, str) else path_or_img
    a = np.asarray(im)
    white = (a >= 255 - tol).all(axis=2)
    lab, _ = ndimage.label(white)
    edge = [v for v in np.unique(np.concatenate(
        [lab[0, :], lab[-1, :], lab[:, 0], lab[:, -1]])) if v]
    return ~np.isin(lab, edge)


def trim_white(path, tol=5):
    im = Image.open(path).convert("RGB")
    a = np.asarray(im)
    keep = a.min(axis=2) < 255 - tol
    ys, xs = np.where(keep.any(axis=1))[0], np.where(keep.any(axis=0))[0]
    if len(xs) and len(ys):
        im = im.crop((xs.min(), ys.min(), xs.max() + 1, ys.max() + 1))
    return im


def nearest_valid(colors, ok):
    """無効な列の色を、左右いちばん近い有効な列からもらう"""
    idx = np.arange(len(ok))
    vi = idx[ok]
    if vi.size == 0:
        return np.full_like(colors, 160)
    li = np.clip(np.searchsorted(vi, idx, "right") - 1, 0, vi.size - 1)
    ri = np.clip(np.searchsorted(vi, idx, "left"),      0, vi.size - 1)
    pick = np.where(np.abs(idx - vi[li]) <= np.abs(idx - vi[ri]), vi[li], vi[ri])
    return colors[pick]


def extend_edges(rgb, pad_top, pad_bottom, tol=TOL):
    """下端（と上端）の白を、その列の実際の色で埋めて、さらに余白ぶん延長する"""
    H, W, _ = rgb.shape
    out = np.empty((H + pad_top + pad_bottom, W, 3), np.uint8)
    out[pad_top:pad_top + H] = rgb

    white = (rgb >= 255 - tol).all(axis=2)

    # --- 下 ---
    lastv = np.where(~white, np.arange(H)[:, None], -1).max(axis=0)   # 列ごとの最終有効行
    ok = lastv >= 0
    seed = nearest_valid(rgb[np.clip(lastv, 0, H - 1), np.arange(W)], ok).astype(np.float32)
    # 列ごとの色をそのまま伸ばすと縦縞になるので、横方向にならしてから伸ばす
    seed = ndimage.gaussian_filter1d(seed, 45, axis=0, mode="nearest")
    lastv = np.where(ok, lastv, H - 1)
    ys = np.arange(H + pad_top + pad_bottom)[:, None] - pad_top
    below = ys > lastv[None, :]
    if below.any():
        dist = np.clip(ys - lastv[None, :], 0, None)
        ramp = np.clip(1.0 - dist / max(pad_bottom + 40, 1) * 0.30, 0.74, 1.0)[..., None]
        out[below] = (seed[None, :, :] * ramp)[below].astype(np.uint8)

    # --- 上 ---
    firstv = np.where(~white, np.arange(H)[:, None], H).min(axis=0)
    okt = firstv < H
    seedt = nearest_valid(rgb[np.clip(firstv, 0, H - 1), np.arange(W)], okt).astype(np.float32)
    seedt = ndimage.gaussian_filter1d(seedt, 45, axis=0, mode="nearest")
    firstv = np.where(okt, firstv, 0)
    above = ys < firstv[None, :]
    if above.any():
        out[above] = seedt[None, :, :].repeat(len(ys), 0)[above].astype(np.uint8)

    im = Image.fromarray(out)
    if pad_bottom > 0 or pad_top > 0:
        band = im.filter(ImageFilter.GaussianBlur(2.5))
        im.paste(band.crop((0, 0, W, pad_top + 4)), (0, 0))
        im.paste(band.crop((0, im.height - pad_bottom - 4, W, im.height)),
                 (0, im.height - pad_bottom - 4))
    return im


def pad_rgba(im, pad_top, pad_bottom):
    if pad_top <= 0 and pad_bottom <= 0:
        return im
    out = Image.new("RGBA", (im.width, im.height + pad_top + pad_bottom), (0, 0, 0, 0))
    out.paste(im, (0, pad_top))
    return out


def fill_horizontally(rgb, mask):
    a = rgb.astype(np.float32).copy()
    H, W, _ = a.shape
    idx = np.arange(W)
    for y in range(H):
        row = mask[y]
        if not row.any():
            continue
        vi = idx[~row]
        if vi.size == 0:
            continue
        li = np.clip(np.searchsorted(vi, idx, "right") - 1, 0, vi.size - 1)
        ri = np.clip(np.searchsorted(vi, idx, "left"),      0, vi.size - 1)
        xl, xr = vi[li], vi[ri]
        w = ((idx - xl) / np.maximum(xr - xl, 1))[:, None]
        a[y, row] = (a[y, xl] * (1 - w) + a[y, xr] * w)[row]
    return a.astype(np.uint8)


def boxes_of(m, min_h=15, min_w=3):
    lab, _ = ndimage.label(m)
    out = []
    for sl in ndimage.find_objects(lab):
        if (sl[0].stop - sl[0].start) > min_h and (sl[1].stop - sl[1].start) > min_w:
            out.append((sl[1].start, sl[1].stop, sl[0].start, sl[0].stop))
    return out


def measure_shift(white_mask, cut_mask):
    """白マスクと切り抜きを、横の位置で1つずつ対応させ、上端と下端のずれの
       中央値を返す。街路樹・電柱・看板のどれでも同じやり方で測れる。"""
    W, C = boxes_of(white_mask), boxes_of(cut_mask)
    diffs = []
    for (x0, x1, y0, y1) in W:
        cx = (x0 + x1) / 2
        cand = [c for c in C if c[0] - 20 <= cx <= c[1] + 20]
        if len(cand) != 1:
            continue
        diffs += [y0 - cand[0][2], y1 - cand[0][3]]
    if len(diffs) < 6:
        return 0, 0
    return int(round(float(np.median(diffs)))), len(diffs) // 2


def shift_v(img, dy):
    if dy == 0:
        return img
    a = np.asarray(img)
    out = np.zeros_like(a)
    if dy > 0: out[dy:] = a[:len(a) - dy]
    else:      out[:len(a) + dy] = a[-dy:]
    return Image.fromarray(out, img.mode)


def save_overlay(img, path):
    img.save(path, "WEBP", quality=WEBP_Q, method=5)


def ground_from(masks, H):
    bottoms = []
    for m in masks:
        lab, _ = ndimage.label(m)
        for s in ndimage.find_objects(lab):
            if (s[0].stop - s[0].start) > 20 and (s[1].stop - s[1].start) > 5:
                bottoms.append(s[0].stop)
    return float(np.median(bottoms)) / H if bottoms else 0.85


# ---------------------------------------------------------------- 本体
def main(src, dst):
    os.makedirs(dst, exist_ok=True)

    # ---- 1周目：読み込んで道路線を測る ----
    bgs, masks = {}, {}
    for p in sorted(glob.glob(os.path.join(src, "*_background.jpg"))):
        place = os.path.basename(p).split("_background")[0]
        im = trim_white(p)
        w = max(1, round(im.width * CANVAS_H / im.height))
        bgs[place] = im.resize((w, CANVAS_H), Image.LANCZOS)
        print(f"背景   {place:8s} {Image.open(p).size} -> {bgs[place].size}")

    for p in sorted(glob.glob(os.path.join(src, "*_overlay_white.png"))):
        place = os.path.basename(p).split("_")[0]
        if place not in bgs:
            print(f"!! {os.path.basename(p)} に対応する背景がありません"); continue
        m = shape_mask(p)
        m = np.asarray(Image.fromarray((m * 255).astype(np.uint8))
                       .resize(bgs[place].size, Image.NEAREST)) > 127
        masks.setdefault(place, {})[os.path.basename(p)] = m

    grounds = {p: ground_from(list(masks.get(p, {}).values()), CANVAS_H) for p in bgs}
    target = min(grounds.values()) if grounds else 0.85

    pads, newH = {}, {}
    for place, g in grounds.items():
        above, below = g * CANVAS_H, (1 - g) * CANVAS_H
        h = max(above / target, below / (1 - target))
        pt, pb = max(0, round(h * target - above)), max(0, round(h * (1 - target) - below))
        pads[place], newH[place] = (pt, pb), CANVAS_H + pt + pb
        print(f"道路線 {place:8s} 画像の {g:.3f} の高さ → 余白 上 {pt} / 下 {pb} px"
              f"  高さ {CANVAS_H} -> {newH[place]}")

    # ---- 2周目：余白を足して書き出す ----
    road = {}
    for place, im in bgs.items():
        pt, pb = pads[place]
        im2 = extend_edges(np.asarray(im), pt, pb)
        bgs[place] = im2
        im2.save(os.path.join(dst, f"{place}_background.jpg"),
                 quality=90, optimize=True, progressive=True)
        edge = np.asarray(im2)[-6:].reshape(-1, 3).mean(axis=0).astype(int)
        road[place] = "#%02X%02X%02X" % tuple(edge)

    for p in sorted(glob.glob(os.path.join(src, "*_overlay_cut.png"))):
        name = os.path.basename(p); place = name.split("_")[0]
        if place not in bgs: continue
        item = name.split("_")[1]
        im = Image.open(p).convert("RGB")
        cm = shape_mask(p)
        rgba = Image.fromarray(np.dstack([np.asarray(im), (cm * 255).astype(np.uint8)]), "RGBA")

        # 白マスクと突き合わせて、縦のずれを測って直す
        wp = os.path.join(src, f"{place}_{item}_overlay_white.png")
        dy, pairs = 0, 0
        if os.path.exists(wp):
            wm = shape_mask(wp)
            if wm.shape != cm.shape:
                wm = np.asarray(Image.fromarray((wm * 255).astype(np.uint8))
                                .resize((cm.shape[1], cm.shape[0]), Image.NEAREST)) > 127
            dy, pairs = measure_shift(wm, cm)
            if dy:
                rgba = shift_v(rgba, dy)

        if rgba.size != (bgs[place].width, CANVAS_H):
            rgba = rgba.resize((bgs[place].width, CANVAS_H), Image.LANCZOS)
        save_overlay(pad_rgba(rgba, *pads[place]), os.path.join(dst, name.replace(".png", ".webp")))
        note = f"位置を {dy:+d} px 直した（{pairs} 組で確認）" if dy else "位置はそのまま"
        print(f"切抜き {name.replace('.png','.webp'):40s} {note}")

    for place, group in masks.items():
        pt, pb = pads[place]
        bg = np.asarray(bgs[place])
        for name, m in group.items():
            mp = np.zeros((newH[place], m.shape[1]), bool)
            mp[pt:pt + CANVAS_H] = m
            white = Image.fromarray(np.dstack([
                np.full((*mp.shape, 3), 255, np.uint8), (mp * 255).astype(np.uint8)]), "RGBA")
            save_overlay(white, os.path.join(dst, name.replace(".png", ".webp")))

            grown = ndimage.binary_dilation(mp, np.ones((GROW, GROW), bool))
            patch = Image.fromarray(np.dstack([fill_horizontally(bg, grown),
                                               (grown * 255).astype(np.uint8)]), "RGBA")
            out = name.replace("_overlay_white.png", "_overlay_patch.webp")
            save_overlay(patch, os.path.join(dst, out))
            print(f"埋め   {out:40s} {patch.size}")

    for p in sorted(glob.glob(os.path.join(src, "*.mp3"))):
        name = re.sub(r"^\d+_", "", os.path.basename(p))
        out = os.path.join(dst, name)
        done = False
        if shutil.which("ffmpeg"):
            done = os.system(f'ffmpeg -v error -y -i "{p}" -map 0:a -vn -codec:a libmp3lame '
                             f'-b:a 128k "{out}"') == 0
        if not done:
            shutil.copy2(p, out)
        print(f"音源   {name:34s} {os.path.getsize(out)/1024/1024:.2f} MB")

    for extra in ("ui-bg.png", "ui-bg.jpg"):
        q = os.path.join(src, extra)
        if os.path.exists(q):
            Image.open(q).convert("RGB").save(os.path.join(dst, "ui-bg.jpg"),
                                              quality=85, optimize=True)
            break

    light = os.path.join(dst, "light")
    os.makedirs(light, exist_ok=True)
    for p in sorted(glob.glob(os.path.join(dst, "*.webp")) + glob.glob(os.path.join(dst, "*.jpg"))):
        im = Image.open(p)
        sm = im.resize((max(1, im.width // 2), max(1, im.height // 2)), Image.LANCZOS)
        o = os.path.join(light, os.path.basename(p))
        save_overlay(sm, o) if p.endswith(".webp") else \
            sm.convert("RGB").save(o, quality=84, optimize=True, progressive=True)

    # ---- 要素の位置一覧（ハイライトと音の両方に使う） ----
    # 白マスクではなく、実際に貼りこむ切り抜き画像から拾う（tools/make_elements.py）
    sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
    from make_elements import build as build_elements
    from organize_assets import organize
    from make_buildings import build as build_buildings
    organize(dst)              # 要素ごとのフォルダに振り分け
    build_elements(dst)
    build_buildings(dst)       # 背景から建物の外形を検出（ハイライト用）

    ref = min(newH, key=lambda p: newH[p])
    print("\n---- index.html の CONFIG にそのまま書ける値 ----")
    print(f'  view:{{ reference:"{ref}", groundLine:{target:.3f}, zoom:1 }},')
    for place in bgs:
        print(f'  {place}: layout:{{ ground:{target:.3f}, scale:{newH[place]/newH[ref]:.4f},'
              f' dy:0, dx:0 }},  roadColor:"{road[place]}"')
    print(f'  const REF_CANVAS_H = {newH[ref]};')


if __name__ == "__main__":
    if len(sys.argv) != 3:
        print(__doc__); sys.exit(1)
    main(sys.argv[1], sys.argv[2])
