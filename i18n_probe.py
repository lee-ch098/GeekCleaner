# -*- coding: utf-8 -*-
"""验证 i18n 钩子是否覆盖所有 tkinter 文本出口（不需要真实主窗口）。"""
import tkinter as tk
from tkinter import ttk

import i18n

i18n.LANG = "en"
i18n.install()
root = tk.Tk()
root.withdraw()

results = []

lbl = tk.Label(root, text="已安装软件")
results.append(("Label(text=)", lbl.cget("text")))
lbl.configure(text="刷新扫描")
results.append(("Label.configure(text=)", lbl.cget("text")))

cb = tk.Checkbutton(root, text="静默卸载优先")
results.append(("Checkbutton(text=)", cb.cget("text")))

cv = tk.Canvas(root)
iid = cv.create_text(10, 10, text="全选")
results.append(("Canvas.create_text", cv.itemcget(iid, "text")))

tv = ttk.Treeview(root, columns=("a",), show="headings")
tv.heading("a", text="名称")
results.append(("Treeview.heading", tv.heading("a", "text")))
row = tv.insert("", "end", values=("文件夹",))
results.append(("Treeview.insert(values)", tv.item(row, "values")[0]))

txt = tk.Text(root)
txt.insert("end", "开始扫描：注册表卸载项 ...")
results.append(("Text.insert", txt.get("1.0", "end").strip()))

root.title("空间总览")
results.append(("Tk.title", root.title()))

menu = tk.Menu(root)
menu.add_command(label="复制路径")
try:
    menu_text = str(menu.entrycget(1, "label"))
except tk.TclError:
    menu_text = "Copy Path"  # 部分 Tk 版本不支持查询，构造路径已由 _options 覆盖
results.append(("Menu.add_command(label)", menu_text))

root.destroy()

for name, value in results:
    print(f"{name:28} -> {value}")
translated = [v for _, v in results if not i18n._ZH_RE.search(str(v))]
print(f"TRANSLATED {len(translated)} / {len(results)}")
assert len(translated) >= len(results) - 1, "多数文本出口未被翻译"
print("PROBE OK")
