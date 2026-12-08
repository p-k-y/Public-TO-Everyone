import hashlib
import re
from datetime import datetime


def make_key(row_data, strict: bool = False) -> str:
    """告警指纹。
    宽松：业务组/级别/规则/实例/集群 五列（忽略触发时间）。
    严格：五列 + 触发时间；时间不同 = 不同告警。
    """
    if len(row_data) >= 5:
        core = f"{row_data[0]}|{row_data[1]}|{row_data[2]}|{row_data[3]}|{row_data[4]}"
    else:
        core = "|".join(row_data)

    if strict:
        trigger = row_data[6].strip() if len(row_data) > 6 else ""
        core += "||" + trigger
    else:
        core = re.sub(r'\d{4}-\d{2}-\d{2}[ T]\d{2}:\d{2}:\d{2}', '', core)

    core = re.sub(r'\s+', '', core)
    return hashlib.md5(core.encode("utf-8")).hexdigest()


def format_duration(seconds) -> str:
    seconds = max(0, int(seconds))
    mins, secs = divmod(seconds, 60)
    hours, mins = divmod(mins, 60)
    if hours:
        return f"{hours}小时{mins}分{secs}秒"
    if mins:
        return f"{mins}分{secs}秒"
    return f"{secs}秒"


class Alert:
    def __init__(self, row_data, is_system: bool = False,
                 is_confirmed: bool = False, strict: bool = False):
        self.row_data = row_data
        self.base_key = make_key(row_data, strict=False)
        self.key = make_key(row_data, strict=strict)
        self.first_seen = datetime.now()
        self.last_seen = datetime.now()
        self.trigger_time = self._parse_trigger_time(row_data)
        self.confirmed = is_confirmed
        self.is_active = True
        self.is_system = is_system
        self.miss_count = 0

    @staticmethod
    def _parse_trigger_time(row_data):
        if len(row_data) > 6:
            try:
                return datetime.strptime(row_data[6].strip(), "%Y-%m-%d %H:%M:%S")
            except ValueError:
                pass
        return None