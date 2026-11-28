#!/usr/bin/env python3
"""
assets/ を要素ごとのフォルダに振り分ける

    python3 tools/organize_assets.py assets

  assets/
    building/   背景（建物の外形）  {通り}_background.jpg / {通り}_music_bg.mp3
    tree/       街路樹 item1        {通り}_item1_overlay_*.webp / {通り}_item1_music_item.mp3
    sign/       看板   item2
    pole/       電柱   item3
    common/     elements.js / buildings.js / slicer.js / ui-bg.jpg
    light/      画像だけの半分解像度セット（中も同じフォルダ分け）

ファイル名は変えません。すでに振り分け済みのものはそのままです。
prepare_assets.py も最後にこれを呼びます。
"""
import sys, os, re, glob, shutil

# 要素の key → フォルダ名。index.html の CONFIG.items の dir と合わせる
DIRS = {"item1": "tree", "item2": "sign", "item3": "pole"}
BG_DIR = "building"
COMMON = ("elements.js", "buildings.js", "slicer.js", "ui-bg.jpg")


def target(name):
    if name in COMMON:
        return "common"
    if re.match(r"^[a-z]+_background\.", name) or re.match(r"^[a-z]+_music_bg", name):
        return BG_DIR
    m = re.match(r"^[a-z]+_(item\d+)_", name)
    if m:
        return DIRS.get(m.group(1), m.group(1))
    return None


def organize(folder):
    moved = 0
    for base in (folder, os.path.join(folder, "light")):
        if not os.path.isdir(base):
            continue
        for p in sorted(glob.glob(os.path.join(base, "*"))):
            if not os.path.isfile(p):
                continue
            sub = target(os.path.basename(p))
            if not sub:
                continue
            os.makedirs(os.path.join(base, sub), exist_ok=True)
            shutil.move(p, os.path.join(base, sub, os.path.basename(p)))
            moved += 1
    print(f"振り分け  {moved} ファイル")


if __name__ == "__main__":
    organize(sys.argv[1] if len(sys.argv) > 1 else "assets")
