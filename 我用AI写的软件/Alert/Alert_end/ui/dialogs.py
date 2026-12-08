import tkinter as tk
from datetime import datetime, timedelta
from tkinter import ttk, messagebox


class ExportDialog(tk.Toplevel):
    """选择时间段导出 Excel。"""

    def __init__(self, parent, callback):
        super().__init__(parent)
        self.title("按时间段导出 Excel")
        self.geometry("520x420")
        self.resizable(False, False)
        self.transient(parent)
        self.grab_set()
        self.callback = callback

        pad = {"padx": 10, "pady": 10}
        frm = ttk.Frame(self)
        frm.pack(fill="x", padx=30, pady=20)

        ttk.Label(frm, text="开始时间：").grid(row=0, column=0, sticky="e", **pad)
        self.start_var = tk.StringVar(value=datetime.now().strftime("%Y-%m-%d 00:00:00"))
        ttk.Entry(frm, textvariable=self.start_var, width=32)\
            .grid(row=0, column=1, sticky="w", **pad)

        ttk.Label(frm, text="结束时间：").grid(row=1, column=0, sticky="e", **pad)
        self.end_var = tk.StringVar(value=datetime.now().strftime("%Y-%m-%d %H:%M:%S"))
        ttk.Entry(frm, textvariable=self.end_var, width=32)\
            .grid(row=1, column=1, sticky="w", **pad)

        quick = ttk.LabelFrame(self, text="快捷选择")
        quick.pack(fill="x", padx=30, pady=5)
        specs = [
            [("今天 (00:00 - 24:00)", lambda: self.set_quick(0))],
            [("☀️ 白班 (今日 8:30 - 18:00)", lambda: self.set_quick(3))],
            [("🌙 夜班 (昨日 18:00 - 今日 8:30)", lambda: self.set_quick(4))],
            [("最近1小时", lambda: self.set_quick(1)),
             ("最近24小时", lambda: self.set_quick(2))],
        ]
        for grp in specs:
            r = ttk.Frame(quick)
            r.pack(fill="x", padx=10, pady=5)
            for text, cmd in grp:
                ttk.Button(r, text=text, command=cmd)\
                    .pack(side="left", fill="x", expand=True, padx=2)

        btns = ttk.Frame(self)
        btns.pack(side="bottom", pady=20)
        ttk.Button(btns, text="✅ 确定导出", command=self.on_ok, width=15)\
            .pack(side="left", padx=15)
        ttk.Button(btns, text="取消", command=self.destroy, width=15)\
            .pack(side="left", padx=15)

    def set_quick(self, mode):
        now = datetime.now()
        if mode == 0:
            s, e = now.strftime("%Y-%m-%d 00:00:00"), now.strftime("%Y-%m-%d 23:59:59")
        elif mode == 1:
            s = (now - timedelta(hours=1)).strftime("%Y-%m-%d %H:%M:%S")
            e = now.strftime("%Y-%m-%d %H:%M:%S")
        elif mode == 2:
            s = (now - timedelta(days=1)).strftime("%Y-%m-%d %H:%M:%S")
            e = now.strftime("%Y-%m-%d %H:%M:%S")
        elif mode == 3:
            s, e = now.strftime("%Y-%m-%d 08:30:00"), now.strftime("%Y-%m-%d 18:00:00")
        else:
            y = now - timedelta(days=1)
            s = y.strftime("%Y-%m-%d 18:00:00")
            e = now.strftime("%Y-%m-%d 08:30:00")
        self.start_var.set(s)
        self.end_var.set(e)

    def on_ok(self):
        try:
            s = datetime.strptime(self.start_var.get().strip(), "%Y-%m-%d %H:%M:%S")
            e = datetime.strptime(self.end_var.get().strip(), "%Y-%m-%d %H:%M:%S")
            if s > e:
                messagebox.showerror("错误", "开始时间不能晚于结束时间！", parent=self)
                return
        except ValueError:
            messagebox.showerror("格式错误", "时间格式输入有误！", parent=self)
            return
        self.destroy()
        self.callback(s, e)