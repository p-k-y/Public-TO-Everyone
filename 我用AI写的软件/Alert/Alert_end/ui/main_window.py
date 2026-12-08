import threading
from datetime import datetime

import tkinter as tk
from tkinter import ttk, messagebox

from core.alert import Alert, make_key, format_duration
from core.config import (
    APP_TITLE, DEFAULT_WIDTH, DEFAULT_HEIGHT, ConfigManager,
)
from core.monitor import MonitorService
from core.services import (
    SoundService, build_export_rows, ask_save_path, write_excel,
)
from ui.dialogs import ExportDialog


class App:
    def __init__(self, root):
        self.root = root
        self.root.title(APP_TITLE)
        self.default_size = (DEFAULT_WIDTH, DEFAULT_HEIGHT)
        self.center_window(*self.default_size)

        self.running = False
        self.alerts = {}
        self.all_history = []
        self.lock = threading.Lock()

        self.config_mgr = ConfigManager()
        self.config = self.config_mgr.data
        self.confirmed_history = set(self.config.get("confirmed_keys", []))

        self.sound = SoundService(self._get_unconfirmed)
        self.monitor = MonitorService(self)

        self._build_ui()
        self._apply_config()
        self.refresh_ui()

    # ============ 供 core 层调用 ============
    @property
    def is_beeping(self):
        return self.sound.beeping

    @is_beeping.setter
    def is_beeping(self, v):
        self.sound.beeping = bool(v)

    def _get_unconfirmed(self):
        with self.lock:
            return [a for a in self.alerts.values() if a.is_active and not a.confirmed]

    def get_strict_mode(self):
        return bool(self.config.get("strict_mode", False))

    def get_refresh_minutes(self):
        s = self.refresh_var.get()
        return int(s) if s.isdigit() else 0

    def get_sleep_settings(self):
        try:
            return bool(self.sleep_mode_var.get()), int(self.sleep_minutes_var.get())
        except Exception:
            return bool(self.sleep_mode_var.get()), 5

    def log(self, msg):
        ts = datetime.now().strftime("%H:%M:%S")
        self.root.after(0, lambda: self.log_text.insert("end", f"[{ts}] {msg}\n"))
        self.root.after(0, lambda: self.log_text.see("end"))

    def refresh_ui_async(self):
        self.root.after(0, self.refresh_ui)

    def stop_async(self):
        self.root.after(0, self.stop)

    def on_monitor_finished(self, context):
        self.running = False
        self.is_beeping = False
        self.root.after(0, lambda: self.start_btn.config(state="normal"))
        self.root.after(0, lambda: self.stop_btn.config(state="disabled"))
        try:
            if context:
                context.close()
        except Exception:
            pass

    def trigger_system_error(self, msg):
        with self.lock:
            key = "SYSTEM_ERROR_ALERT"
            if key not in self.alerts:
                a = Alert([msg, "系统", "监控软件自身状态", "-", "-", "-", "-"],
                          is_system=True)
                a.key = a.base_key = key
                self.alerts[key] = a
                self.all_history.append(a)
                self.is_beeping = True
                self.log(f"🚨 {msg}")

    def remove_system_error(self):
        with self.lock:
            self.alerts.pop("SYSTEM_ERROR_ALERT", None)
            if not self._get_unconfirmed():
                self.is_beeping = False

    # ============ 窗口布局 ============
    def center_window(self, w, h):
        sw, sh = self.root.winfo_screenwidth(), self.root.winfo_screenheight()
        self.root.geometry(f"{w}x{h}+{(sw - w) // 2}+{(sh - h) // 2}")

    def layout_quarter(self):
        sw, sh = self.root.winfo_screenwidth(), self.root.winfo_screenheight()
        self.root.geometry(f"{sw // 2}x{sh // 2}+0+0")

    def layout_half(self):
        sw, sh = self.root.winfo_screenwidth(), self.root.winfo_screenheight()
        self.root.geometry(f"{sw // 2}x{sh}+0+0")

    def layout_full(self):
        self.root.state("zoomed")

    def layout_default(self):
        self.root.state("normal")
        self.center_window(*self.default_size)

    # ============ 配置 ============
    def save_config(self):
        self.config["last_url"] = self.url_var.get().strip()
        self.config["selector"] = self.selector_var.get().strip()
        self.config["interval"] = max(1, int(self.interval_var.get()))
        self.config["refresh_minutes"] = self.get_refresh_minutes()
        self.config["sleep_mode"] = bool(self.sleep_mode_var.get())
        self.config["strict_mode"] = bool(self.strict_mode_var.get())
        try:
            self.config["sleep_minutes"] = max(1, int(self.sleep_minutes_var.get()))
        except Exception:
            self.config["sleep_minutes"] = 5
        self.config["confirmed_keys"] = list(self.confirmed_history)
        self.config_mgr.save()

    def _apply_config(self):
        self.url_combo["values"] = self.config.get("urls", [])
        if self.config.get("last_url"):
            self.url_var.set(self.config["last_url"])
        self.selector_var.set(self.config.get("selector", "auto"))
        self.interval_var.set(self.config.get("interval", 2))
        rm = self.config.get("refresh_minutes", 10)
        self.refresh_var.set(str(rm) if rm else "不刷新")
        self.sleep_mode_var.set(self.config.get("sleep_mode", False))
        self.sleep_minutes_var.set(str(self.config.get("sleep_minutes", 5)))
        strict = self.config.get("strict_mode", False)
        self.strict_mode_var.set(strict)
        self.strict_btn.config(text=f"🎯 严格模式: {'开' if strict else '关'}")

    # ============ 构建界面 ============
    def _build_ui(self):
        pad = {"padx": 8, "pady": 4}

        # 顶部布局按钮
        top = ttk.Frame(self.root)
        top.pack(fill="x", **pad)
        for text, cmd in [("◱ 1/4 屏", self.layout_quarter),
                          ("◧ 1/2 屏", self.layout_half),
                          ("⛶ 全屏", self.layout_full)]:
            ttk.Button(top, text=text, command=cmd).pack(side="left", padx=2)
        ttk.Button(top, text="🔲 恢复默认", command=self.layout_default)\
            .pack(side="left", padx=10)

        # 配置区
        frm = ttk.LabelFrame(self.root, text="监控配置")
        frm.pack(fill="x", **pad)
        ttk.Label(frm, text="告警平台地址：").grid(row=0, column=0, sticky="e", **pad)
        self.url_var = tk.StringVar()
        self.url_combo = ttk.Combobox(frm, textvariable=self.url_var, width=80)
        self.url_combo.grid(row=0, column=1, columnspan=5, sticky="we", **pad)

        ttk.Label(frm, text="选择器：").grid(row=1, column=0, sticky="e", **pad)
        self.selector_var = tk.StringVar(value="auto")
        ttk.Entry(frm, textvariable=self.selector_var, width=15)\
            .grid(row=1, column=1, sticky="w", **pad)

        ttk.Label(frm, text="检查间隔(秒)：").grid(row=1, column=2, sticky="e", **pad)
        self.interval_var = tk.IntVar(value=2)
        ttk.Spinbox(frm, from_=1, to=60, textvariable=self.interval_var, width=5)\
            .grid(row=1, column=3, sticky="w", **pad)

        ttk.Label(frm, text="自动刷新网页：").grid(row=1, column=4, sticky="e", **pad)
        self.refresh_var = tk.StringVar(value="10")
        ttk.Combobox(frm, textvariable=self.refresh_var,
                     values=["不刷新", "5", "10", "60"], width=8, state="readonly")\
            .grid(row=1, column=5, sticky="w", **pad)
        frm.columnconfigure(1, weight=1)

        # 操作按钮区
        btn = ttk.Frame(self.root)
        btn.pack(fill="x", **pad)
        self.start_btn = ttk.Button(btn, text="▶ 开始监控", command=self.start)
        self.start_btn.pack(side="left", padx=4)
        self.stop_btn = ttk.Button(btn, text="⏹ 停止", command=self.stop, state="disabled")
        self.stop_btn.pack(side="left", padx=4)
        ttk.Button(btn, text="🔄 刷新清空", command=self.clear_data)\
            .pack(side="left", padx=4)
        ttk.Button(btn, text="📊 导出 Excel", command=self.export_excel)\
            .pack(side="left", padx=20)

        self.sleep_mode_var = tk.BooleanVar()
        ttk.Checkbutton(btn, text="💤 睡眠模式 (持续 >",
                        variable=self.sleep_mode_var, command=self.save_config)\
            .pack(side="left", padx=(10, 0))
        self.sleep_minutes_var = tk.StringVar(value="5")
        cb = ttk.Combobox(btn, textvariable=self.sleep_minutes_var,
                          values=["2", "5", "8", "10"], width=4, state="readonly")
        cb.pack(side="left")
        cb.bind("<<ComboboxSelected>>", lambda e: self.save_config())
        ttk.Label(btn, text="分钟才响)").pack(side="left", padx=(0, 10))

        tk.Button(btn, text="🧹 清空确认", bg="#f0f0f0",
                  command=self.clear_confirmed_history).pack(side="left", padx=6)
        self.strict_mode_var = tk.BooleanVar()
        self.strict_btn = ttk.Button(btn, text="🎯 严格模式: 关",
                                     command=self.toggle_strict_mode)
        self.strict_btn.pack(side="left", padx=6)

        # 状态
        self.status_var = tk.StringVar(value="就绪")
        ttk.Label(self.root, textvariable=self.status_var, foreground="blue")\
            .pack(anchor="w", **pad)

        # 上下分栏
        self.paned = ttk.PanedWindow(self.root, orient=tk.VERTICAL)
        self.paned.pack(fill="both", expand=True, **pad)

        # 告警列表
        list_frm = ttk.LabelFrame(self.paned, text="当前告警（双击可确认/静音）")
        self.paned.add(list_frm, weight=2)
        cols = ("status", "active", "c0", "c1", "c2", "c3", "c4",
                "c5", "c6", "c7", "c8", "c9", "duration")
        heads = ["确认", "网页状态", "业务组", "级别", "规则", "目标实例", "目标集群",
                 "触发值", "触发时间", "持续(min)", "备注", "标签", "记录时长"]
        widths = [60, 70, 130, 60, 200, 150, 150, 80, 150, 80, 60, 180, 100]

        self.tree = ttk.Treeview(list_frm, columns=cols, show="headings", height=6)
        for c, h, w in zip(cols, heads, widths):
            self.tree.heading(c, text=h)
            self.tree.column(c, width=w, anchor="w")
        self.tree.pack(fill="both", expand=True, side="left")
        self.tree.bind("<Double-1>", lambda e: self.confirm_selected())
        self.tree.tag_configure("system_error", foreground="red")
        self.tree.tag_configure("recovered", foreground="#999999")

        sby = ttk.Scrollbar(list_frm, command=self.tree.yview)
        sby.pack(side="right", fill="y")
        sbx = ttk.Scrollbar(list_frm, orient="horizontal", command=self.tree.xview)
        sbx.pack(side="bottom", fill="x")
        self.tree.config(yscrollcommand=sby.set, xscrollcommand=sbx.set)
        self.tree.bind("<MouseWheel>",
                       lambda e: self.tree.yview_scroll(int(-e.delta / 120), "units"))

        # 日志
        log_frm = ttk.LabelFrame(self.paned, text="运行日志 (可拖拽分割线调整大小)")
        self.paned.add(log_frm, weight=8)
        self.log_text = tk.Text(log_frm, wrap="word")
        self.log_text.pack(fill="both", expand=True, side="left")
        lsb = ttk.Scrollbar(log_frm, command=self.log_text.yview)
        lsb.pack(side="right", fill="y")
        self.log_text.config(yscrollcommand=lsb.set)

        self.root.after(200, self._init_sash)

    def _init_sash(self):
        try:
            self.root.update_idletasks()
            h = self.paned.winfo_height()
            if h > 100:
                self.paned.sashpos(0, int(h * 0.2))
        except Exception:
            pass

    # ============ 用户操作 ============
    def clear_confirmed_history(self):
        if not messagebox.askyesno("确认", "清空后，所有告警再次出现时都会重新响铃。"):
            return
        self.confirmed_history.clear()
        self.save_config()
        self.log("🧹 已清空历史确认记录。")

    def toggle_strict_mode(self):
        new_mode = not self.config.get("strict_mode", False)
        if self.alerts and not messagebox.askyesno(
                "切换匹配模式",
                "严格模式：五列相同但触发时间不同 → 另起一行\n"
                "宽松模式：五列相同 → 视为同一条告警\n\n是否继续？"):
            return
        self.config["strict_mode"] = new_mode
        self.strict_mode_var.set(new_mode)
        self.strict_btn.config(text=f"🎯 严格模式: {'开' if new_mode else '关'}")
        self._rebuild_alerts()
        self.save_config()
        self.log("🎯 已切换到" + ("严格" if new_mode else "宽松") + "模式")

    def _rebuild_alerts(self):
        strict = self.config.get("strict_mode", False)
        with self.lock:
            merged = {}
            for a in self.alerts.values():
                if a.is_system:
                    merged[a.key] = a
                    continue
                a.key = make_key(a.row_data, strict=strict)
                a.base_key = make_key(a.row_data, strict=False)
                if a.key in self.confirmed_history or a.base_key in self.confirmed_history:
                    a.confirmed = True
                if a.key in merged:
                    old = merged[a.key]
                    old.first_seen = min(old.first_seen, a.first_seen)
                    old.last_seen = max(old.last_seen, a.last_seen)
                    old.is_active = old.is_active or a.is_active
                    old.confirmed = old.confirmed or a.confirmed
                else:
                    merged[a.key] = a
            self.alerts = merged
        for iid in self.tree.get_children():
            self.tree.delete(iid)
        self.refresh_ui()

    def clear_data(self):
        if not messagebox.askyesno("确认", "确定要清空当前所有的告警记录并停止响铃吗？"):
            return
        with self.lock:
            self.alerts.clear()
            self.all_history.clear()
            self.is_beeping = False
        for iid in self.tree.get_children():
            self.tree.delete(iid)
        self.log("🔄 已清空列表。")

    def start(self):
        url = self.url_var.get().strip()
        if not url or self.running:
            return
        self.save_config()
        self.running = True
        self.start_btn.config(state="disabled")
        self.stop_btn.config(state="normal")
        self.status_var.set("监控中...")
        self.log(f"启动监控: {url}")
        threading.Thread(target=self.monitor.run,
                         args=(url, self.interval_var.get()),
                         daemon=True).start()

    def stop(self):
        if not self.running:
            return
        self.running = False
        self.is_beeping = False
        self.start_btn.config(state="normal")
        self.stop_btn.config(state="disabled")
        self.status_var.set("已停止")
        self.log("已停止监控")

    def confirm_selected(self):
        sel = self.tree.selection()
        if not sel:
            return
        count = 0
        with self.lock:
            for k in sel:
                a = self.alerts.get(k)
                if not a:
                    continue
                if not a.confirmed:
                    a.confirmed = True
                    count += 1
                self.confirmed_history.add(k)
                self.confirmed_history.add(a.base_key)
            self.save_config()
            if not self._get_unconfirmed():
                self.is_beeping = False
        self.refresh_ui()
        if count:
            self.log(f"已确认 {count} 条告警。")

    def export_excel(self):
        if not self.all_history:
            messagebox.showinfo("提示", "目前没有抓取到任何记录可以导出！")
            return
        ExportDialog(self.root, self._do_export)

    def _do_export(self, s, e):
        with self.lock:
            rows = build_export_rows(self.all_history, s, e)
        if not rows:
            messagebox.showinfo("提示", "该时间段内没有数据。")
            return
        path = ask_save_path()
        if not path:
            return
        try:
            write_excel(path, rows)
            self.log(f"✅ 导出成功 ({len(rows)} 条)")
            messagebox.showinfo("成功", f"成功导出 {len(rows)} 条记录！")
        except Exception as ex:
            messagebox.showerror("导出失败", str(ex))

    def refresh_ui(self):
        with self.lock:
            existing = set(self.tree.get_children())
            current = set()
            for k, a in self.alerts.items():
                current.add(k)
                dur = (datetime.now() - a.first_seen).total_seconds() if a.is_active \
                    else (a.last_seen - a.first_seen).total_seconds()
                data = list(a.row_data) + ["-"] * max(0, 10 - len(a.row_data))
                vals = (["已确认" if a.confirmed else "未确认",
                         "活跃" if a.is_active else "已恢复"]
                        + data[:10] + [format_duration(dur)])
                tags = ("system_error",) if a.is_system else \
                       (("recovered",) if not a.is_active else ())
                if k in existing:
                    self.tree.item(k, values=vals, tags=tags)
                else:
                    self.tree.insert("", "end", iid=k, values=vals, tags=tags)
            for iid in existing - current:
                self.tree.delete(iid)