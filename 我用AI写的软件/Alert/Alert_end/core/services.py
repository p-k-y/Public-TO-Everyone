import threading
import time
from datetime import datetime
from tkinter import filedialog

import winsound
import xlsxwriter

from core.alert import format_duration


class SoundService:
    """独立线程响铃：按最老未确认告警的时长逐渐加急。"""

    def __init__(self, get_unconfirmed):
        self._get_unconfirmed = get_unconfirmed
        self.beeping = False
        threading.Thread(target=self._loop, daemon=True).start()

    def _loop(self):
        while True:
            if not self.beeping:
                time.sleep(0.2)
                continue
            alerts = self._get_unconfirmed()
            if not alerts:
                self.beeping = False
                continue

            oldest = min(alerts, key=lambda a: a.first_seen)
            minutes = (datetime.now() - oldest.first_seen).total_seconds() / 60
            if minutes < 1:
                freq, dur, gap = 800, 150, 1.5
            elif minutes < 2:
                freq, dur, gap = 1000, 300, 1.0
            elif minutes < 3:
                freq, dur, gap = 1200, 500, 0.8
            else:
                freq, dur, gap = 1600, 700, 0.5

            try:
                winsound.Beep(freq, dur)
            except Exception:
                pass
            for _ in range(int(gap * 10)):
                if not self.beeping:
                    break
                time.sleep(0.1)


# ---------- Excel 导出 ----------
def build_export_rows(all_history, start_time, end_time) -> list:
    rows = []
    for a in all_history:
        if not (start_time <= a.first_seen <= end_time):
            continue
        data = list(a.row_data) + ["-"] * max(0, 10 - len(a.row_data))
        if a.is_active:
            dur_str, total_sec = "未恢复(持续中)", \
                int((datetime.now() - a.first_seen).total_seconds())
        else:
            total_sec = int((a.last_seen - a.first_seen).total_seconds())
            dur_str = format_duration(total_sec)

        rows.append({
            "业务组": data[0], "级别": data[1], "规则名称": data[2],
            "目标实例": data[3], "目标集群": data[4], "触发值": data[5],
            "触发时间": data[6], "持续(分钟)": data[7], "备注": data[8],
            "标签": data[9],
            "软件记录时长": dur_str,
            "软件记录秒数": total_sec,
            "捕获时间": a.first_seen.strftime("%Y-%m-%d %H:%M:%S"),
            "最后出现": a.last_seen.strftime("%Y-%m-%d %H:%M:%S"),
            "网页当前状态": "活跃" if a.is_active else "已恢复",
            "人工确认状态": "已确认" if a.confirmed else "未确认",
        })
    return rows


def ask_save_path() -> str:
    return filedialog.asksaveasfilename(
        defaultextension=".xlsx",
        filetypes=[("Excel 文件", "*.xlsx")],
        initialfile=f"告警记录_{datetime.now().strftime('%Y%m%d_%H%M%S')}.xlsx",
    )


def write_excel(path: str, rows: list) -> None:
    wb = xlsxwriter.Workbook(path)
    ws = wb.add_worksheet()
    headers = list(rows[0].keys())
    for c, h in enumerate(headers):
        ws.write(0, c, h)
    for r, row in enumerate(rows, start=1):
        for c, h in enumerate(headers):
            ws.write(r, c, row[h])
    wb.close()