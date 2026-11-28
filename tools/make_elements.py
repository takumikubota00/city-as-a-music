#!/usr/bin/env python3
"""
要素の位置一覧（assets/common/elements.js）を作る

ハイライトの枠は「画面に実際に貼りこまれている切り抜き画像」と一致していなければ
意味がないので、白マスクではなく **_overlay_cut.webp の不透明な部分** から拾います。
（以前は白マスクから拾っていたため、銀座の看板・電柱で枠と絵がずれていました）

    python3 tools/make_elements.py assets

  横に大きく重なり、縦にもほぼ接している破片は1つの要素にまとめます
  （1本の木が枝で2つに割れて写っている、など）。
  面積が MIN_AREA px 未満の点は、ゴミとして捨てます。

音はこの一覧をもとに鳴らします。枠の左端 = 音の鳴りはじめ、枠の横幅 = 音の長さ。
"""
import sys, os, glob, json
import numpy as np
from PIL import Image
from scipy import ndimage

Image.MAX_IMAGE_PIXELS = None
ALPHA     = 128    # これより不透明な画素を要素とみなす
MIN_AREA  = 150    # これより小さい破片は捨てる（px）
MIN_W, MIN_H = 4, 10
MERGE_GAP = 30     # 縦のすき間がこれ以下で、横に半分以上重なる破片はまとめる（px）


def boxes_from_cut(path):
    a = np.asarray(Image.open(path).convert("RGBA"))[:, :, 3] > ALPHA
    a = ndimage.binary_opening(a, iterations=1)
    lab, n = ndimage.label(a)
    if n == 0:
        return []
    area = ndimage.sum(a, lab, range(1, n + 1))
    boxes = []   # [x0, y0, x1, y1]
    for sl, s in zip(ndimage.find_objects(lab), area):
        if s < MIN_AREA:
            continue
        boxes.append([sl[1].start, sl[0].start, sl[1].stop, sl[0].stop])

    merged = True
    while merged:
        merged = False
        for i in range(len(boxes)):
            for j in range(i + 1, len(boxes)):
                A, B = boxes[i], boxes[j]
                ov = min(A[2], B[2]) - max(A[0], B[0])
                narrow = min(A[2] - A[0], B[2] - B[0])
                gap = max(A[1], B[1]) - min(A[3], B[3])
                if ov > 0.5 * narrow and gap <= MERGE_GAP:
                    boxes[i] = [min(A[0], B[0]), min(A[1], B[1]), max(A[2], B[2]), max(A[3], B[3])]
                    del boxes[j]
                    merged = True
                    break
            if merged:
                break

    out = [[int(x0), int(y0), int(x1 - x0), int(y1 - y0)] for x0, y0, x1, y1 in boxes
           if x1 - x0 >= MIN_W and y1 - y0 >= MIN_H]
    return sorted(out)


def build(folder):
    data = {"canvas": {}, "places": {}}
    cuts = [p for p in glob.glob(os.path.join(folder, "**", "*_overlay_cut.webp"), recursive=True)
            if os.sep + "light" + os.sep not in p]
    for p in sorted(cuts):
        place, item = os.path.basename(p).split("_")[:2]
        w, h = Image.open(p).size
        data["canvas"][place] = [w, h]
        data["places"].setdefault(place, {})[item] = boxes_from_cut(p)
    os.makedirs(os.path.join(folder, "common"), exist_ok=True)
    with open(os.path.join(folder, "common", "elements.js"), "w") as f:
        f.write("window.ELEMENTS=" + json.dumps(data, separators=(",", ":")) + ";\n")
    for place, g in sorted(data["places"].items()):
        for item, b in sorted(g.items()):
            print(f"  {place}_{item}: {len(b):3d} 個")
    total = sum(len(v) for g in data["places"].values() for v in g.values())
    print(f"一覧   elements.js  要素 {total} 個")
    return data


if __name__ == "__main__":
    build(sys.argv[1] if len(sys.argv) > 1 else "assets")
