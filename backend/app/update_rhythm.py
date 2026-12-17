"""账号更新节奏的统一判定口径。

首页「更新任务」（publish-accounts/reminders）与「本周创作计划」（dashboard/weekly-plan）
必须共用本模块的判定，避免两处口径不一致导致「周计划无需更新、更新任务却提示今天更新」。

判定优先级：
  1. 手动指定（AccountPlanDay.want_update）：强制更新 / 强制无需更新；
  2. 改期留下的非更新日（AccountSkipDate）：强制不更新；
  3. 默认：按账号更新频率 + 最近一次公开作品/已发布制作的日期推算。
"""
from datetime import datetime

from sqlalchemy.orm import Session

from .models import AccountPlanDay, AccountSkipDate, DouyinImport, Production

RHYTHM_INTERVALS = {"日更": 1, "隔日更": 2, "周更": 7}


def latest_publish_dates(db: Session, account_ids: list):
    """各账号最近一次公开作品 / 已发布制作的日期，作为更新节奏推算锚点。"""
    latest = {}
    if not account_ids:
        return latest
    rows = (
        db.query(DouyinImport.account_id, DouyinImport.create_time)
        .filter(
            DouyinImport.account_id.in_(account_ids),
            DouyinImport.create_time.isnot(None),
            DouyinImport.data_status != "删除",
        )
        .all()
    )
    for aid, raw in rows:
        try:
            ts = int(raw)
            if ts > 10_000_000_000:
                ts //= 1000
            day = datetime.fromtimestamp(ts).date()
        except (ValueError, OSError, TypeError):
            continue
        if aid not in latest or day > latest[aid]:
            latest[aid] = day
    pubs = (
        db.query(Production.publish_account_id, Production.published_at)
        .filter(
            Production.publish_account_id.in_(account_ids),
            Production.status.in_(["已发布", "已完成"]),
            Production.published_at.isnot(None),
        )
        .all()
    )
    for aid, published_at in pubs:
        day = published_at.date()
        if aid not in latest or day > latest[aid]:
            latest[aid] = day
    return latest


def load_day_flags(db: Session, account_ids: list):
    """读取手动覆盖标记，返回 (skip_dates, day_overrides)。

    - skip_dates: {(account_id, 'YYYY-MM-DD'), ...} 改期后原日期强制不更新
    - day_overrides: {(account_id, 'YYYY-MM-DD'): bool} 手动指定更新/无需更新
    """
    skip_dates = set()
    day_overrides = {}
    if not account_ids:
        return skip_dates, day_overrides
    skip_dates = {
        (aid, day_str)
        for aid, day_str in db.query(
            AccountSkipDate.account_id, AccountSkipDate.skip_date
        ).filter(AccountSkipDate.account_id.in_(account_ids)).all()
    }
    day_overrides = {
        (aid, day_str): bool(want)
        for aid, day_str, want in db.query(
            AccountPlanDay.account_id, AccountPlanDay.plan_date, AccountPlanDay.want_update
        ).filter(AccountPlanDay.account_id.in_(account_ids)).all()
    }
    return skip_dates, day_overrides


def expected_update_reason(day, rhythm: str, day_key, day_overrides: dict, skip_dates: set):
    """生成格子文案：手动指定 / 改期跳过 / 节奏推算。"""
    if day_key in day_overrides:
        return "手动设为更新日" if day_overrides[day_key] else "手动设为无需更新"
    if day_key in skip_dates:
        return "该日已取消排期"
    return f"非{rhythm}更新日"


def is_expected_update(day, rhythm: str, last_published, anchor_day, day_key=None, skip_dates=None, day_overrides=None):
    """统一判定某天是否应更新。

    优先级：手动指定 > 改期跳过 > `${rhythm}` + 最近发布日推算。
    - 有历史发布：从最近发布日往后每隔 interval 天为更新节点；
    - 从未发布：从 anchor_day（调用方传入本周一）往后推算。
    """
    if day_key is not None and day_overrides and day_key in day_overrides:
        return bool(day_overrides[day_key])
    interval = RHYTHM_INTERVALS.get(rhythm or "日更", 1)
    base = last_published or anchor_day
    delta = (day - base).days
    expected = delta >= 0 and delta % interval == 0
    if day_key is not None and skip_dates and day_key in skip_dates:
        expected = False
    return expected
