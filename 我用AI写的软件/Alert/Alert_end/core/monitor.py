import re
import time
from datetime import datetime

from playwright.sync_api import sync_playwright

from core.alert import Alert, make_key
from core.config import USER_DATA_DIR

JS_EXTRACT_ROWS = """
() => {
    let rows = document.querySelectorAll('div[role="row"], tr');
    let result = [];
    for (let r of rows) {
        let cells = r.querySelectorAll('div[role="cell"], div[role="gridcell"], td');
        if (cells.length > 0) {
            let rowData = Array.from(cells).map(c => c.innerText.trim());
            result.push(rowData);
        }
    }
    return result;
}
"""


class MonitorService:
    """后台监控线程：启浏览器、抓数据、更新告警状态。"""

    def __init__(self, app):
        self.app = app

    def run(self, url: str, interval: int):
        app = self.app
        context = None
        try:
            with sync_playwright() as p:
                app.log("启动浏览器 (免扫码持久化)...")
                context = p.chromium.launch_persistent_context(
                    USER_DATA_DIR, channel="msedge", headless=False,
                )
                page = context.pages[0] if context.pages else context.new_page()

                app.log("正在加载网页...")
                try:
                    page.goto(url, wait_until="domcontentloaded", timeout=15000)
                except Exception as e:
                    app.log(f"初次加载超时: {e}")

                is_ready = False
                wait_count = 0
                last_refresh = time.time()
                error_streak = 0

                while app.running:
                    try:
                        # 定时刷新
                        refresh = app.get_refresh_minutes()
                        if refresh and time.time() - last_refresh > refresh * 60:
                            app.log(f"🔄 定时刷新网页 (每 {refresh} 分钟)...")
                            page.reload(wait_until="domcontentloaded", timeout=15000)
                            last_refresh = time.time()
                            is_ready = False
                            time.sleep(3)
                            continue

                        # 等待页面就绪
                        if not is_ready:
                            body = page.inner_text("body")
                            if "扫码登录" in body or "Sign in" in body or "Login" in body:
                                raise Exception("登录失效，需要重新扫码！")
                            if ("duty-oncall" in page.url
                                    or "活跃P0告警总数" in body
                                    or "P0活跃告警明细" in body):
                                is_ready = True
                                error_streak = 0
                                app.log("✅ 已识别到告警大盘页面，开始监控！")
                                app.remove_system_error()
                            else:
                                if wait_count % 10 == 0:
                                    app.log("等待页面就绪 (请扫码或点击菜单)...")
                                wait_count += 1
                                time.sleep(2)
                                continue

                        # 抓取 + 更新
                        rows = page.evaluate(JS_EXTRACT_ROWS) or []
                        self._update_alerts(self._clean_rows(rows))
                        app.refresh_ui_async()
                        error_streak = 0

                    except Exception as e:
                        err = str(e)
                        if "has been closed" in err or "Target page" in err:
                            app.log("⚠️ 浏览器已被手动关闭，自动停止监控。")
                            app.stop_async()
                            break
                        if "Execution context was destroyed" not in err and "navigation" not in err:
                            error_streak += 1
                            app.log(f"⚠️ 监控异常({error_streak}/3): {err}")
                            if error_streak >= 3 or "登录失效" in err:
                                app.trigger_system_error("🚨 监控异常：网页掉线、断网或需要重新登录！")
                                error_streak = 0
                                time.sleep(5)
                                continue
                            time.sleep(3)
                        else:
                            is_ready = False
                            time.sleep(3)
                            continue

                    time.sleep(interval)

        except Exception as e:
            app.log(f"❌ 浏览器严重异常: {e}")
            app.trigger_system_error("🚨 监控进程崩溃，请检查网络或重开软件！")
        finally:
            app.on_monitor_finished(context)

    # ---------- 内部 ----------
    @staticmethod
    def _clean_rows(rows) -> list:
        clean, seen = [], set()
        for row in rows:
            if not row or not any(row):
                continue
            text = " ".join(row)
            if len(row) < 3 and len(text) < 20:
                continue
            if ("业务组" in text and "级别" in text) or "No data" in text:
                continue
            if not any(k in text for k in ["告警", "P0", "P1", "P2", "P3", "P4", "P5",
                                            "故障", "异常", "超时"]):
                continue

            time_idx = next((i for i, c in enumerate(row)
                             if re.search(r'\d{4}-\d{2}-\d{2}[ T]\d{2}:\d{2}:\d{2}', c)), -1)
            aligned = row[:4] + ['-'] + row[4:] if time_idx == 5 else row
            final = aligned[:10] + ['-'] * max(0, 10 - len(aligned))
            if str(final) not in seen:
                seen.add(str(final))
                clean.append(final)
        return clean

    def _update_alerts(self, rows):
        app = self.app
        strict = app.get_strict_mode()

        with app.lock:
            current_keys = set()
            for row in rows:
                key = make_key(row, strict=strict)
                base_key = make_key(row, strict=False)
                current_keys.add(key)

                if key in app.alerts:
                    alert = app.alerts[key]
                    alert.miss_count = 0
                    alert.row_data = row
                    alert.base_key = base_key
                    if not alert.is_active:
                        alert.is_active = True
                        alert.confirmed = (key in app.confirmed_history) or \
                                          (base_key in app.confirmed_history)
                    alert.last_seen = datetime.now()
                else:
                    hist_ok = (key in app.confirmed_history) or \
                              (base_key in app.confirmed_history)
                    alert = Alert(row, is_confirmed=hist_ok, strict=strict)
                    app.alerts[key] = alert
                    app.all_history.append(alert)
                    tag = "✅ 再次出现(已静音)" if hist_ok else "🚨 抓到真实告警"
                    app.log(f"{tag}: {row[0][:20] if row else '...'}")

            # 消失检测
            for k, a in app.alerts.items():
                if k not in current_keys:
                    a.miss_count += 1
                    if a.miss_count >= 3 and a.is_active:
                        a.is_active = False
                        a.last_seen = datetime.now()

            # 是否响铃
            unconfirmed = [a for a in app.alerts.values()
                           if a.is_active and not a.confirmed]
            sleep_on, threshold = app.get_sleep_settings()
            if sleep_on:
                app.is_beeping = any(
                    self._extract_duration(a.row_data) > threshold for a in unconfirmed
                )
            else:
                app.is_beeping = len(unconfirmed) > 0

    @staticmethod
    def _extract_duration(row_data) -> int:
        if len(row_data) > 7:
            nums = re.findall(r'\d+', row_data[7].strip())
            if nums:
                try:
                    return int(nums[0])
                except ValueError:
                    pass
        return 0