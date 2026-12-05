# -*- coding: utf-8 -*-
"""生成英文版构建目录：源码逐字复制，仅把 i18n.LANG 从 zh 切到 en。

英文版与中文版共用同一份逻辑；所有功能性中文匹配（驱动/系统软件识别、
品牌图标、垃圾类别）保持原样，翻译只在 tkinter 文本出口生效。
"""
from __future__ import annotations

import os
import shutil
import sys

ROOT = os.path.dirname(os.path.abspath(__file__))
OUT = os.path.join(ROOT, "_build_en")

NEEDED = ("main.py", "ui.py", "space.py", "theme.py", "icons.py", "core.py",
          "disk.py", "i18n.py", "verify.py", "ui_smoke.py", "ui_shot.py",
          "GeekCleaner.ico")


def main() -> int:
    if os.path.isdir(OUT):
        shutil.rmtree(OUT)
    os.makedirs(OUT)
    copied = 0
    for name in sorted(os.listdir(ROOT)):
        src = os.path.join(ROOT, name)
        if os.path.isdir(src) or not name.endswith((".py", ".ico")):
            continue
        dst = os.path.join(OUT, name)
        if name == "i18n.py":
            lines = open(src, encoding="utf-8-sig").readlines()
            found = False
            for i, line in enumerate(lines):
                if line.startswith('LANG = "zh"'):
                    lines[i] = line.replace('LANG = "zh"', 'LANG = "en"', 1)
                    found = True
                    break
            if not found:
                raise RuntimeError('i18n.py 中未找到 LANG = "zh" 声明行')
            with open(dst, "w", encoding="utf-8") as f:
                f.writelines(lines)
        else:
            shutil.copy2(src, dst)
        copied += 1
    lang = [line.strip() for line in
            open(os.path.join(OUT, "i18n.py"), encoding="utf-8")
            if line.startswith("LANG =")][0]
    missing = [n for n in NEEDED if not os.path.isfile(os.path.join(OUT, n))]
    print("EN_BUILD_DIR:", OUT)
    print("FILES:", copied, "|", lang.split("#")[0].strip(), "| missing:", missing)
    assert not missing and lang.startswith('LANG = "en"'), "英文构建目录不完整"
    return 0


if __name__ == "__main__":
    sys.exit(main())
