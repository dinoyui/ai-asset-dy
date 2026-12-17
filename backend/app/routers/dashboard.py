from datetime import datetime, time, timedelta

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import and_, or_
from sqlalchemy.orm import Session, selectinload

from ..auth import get_current_user, scope_filter
from ..database import get_db
from ..models import (
    AccountPlanDay,
    AccountSkipDate,
    Category,
    Character,
    DouyinImport,
    Idea,
    Production,
    ProductionCharacter,
    PublishAccount,
    PublishStat,
    User,
)
from ..schemas import IdeaArrangeIn, WeeklyBatchIn, WeeklySetDayIn
from ..update_rhythm import (
    expected_update_reason,
    is_expected_update,
    latest_publish_dates,
    load_day_flags,
)
from .ideas import arrange_idea
from .publish_stats import summary as publish_summary

router = APIRouter(prefix="/dashboard", tags=["dashboard"])

TREND_DAYS = 14


def _latest(video: Production):
    if not video.stats:
        return None
    return sorted(video.stats, key=lambda s: s.recorded_at or datetime.min)[-1]


def _collect(db: Session, model, user: User, scope: str = "all"):
    q = db.query(model)
    return scope_filter(q, model, user, scope).all()


def _trend_frame():
    """近 14 天日期轴（由远到近）与日期 → 下标映射。"""
    today = datetime.now().date()
    dates = [today - timedelta(days=i) for i in range(TREND_DAYS - 1, -1, -1)]
    return dates, {d.strftime("%m-%d"): i for i, d in enumerate(dates)}


def _bucket(trend, dt, index):
    if not dt:
        return None
    return index.get(dt.strftime("%m-%d"))


def _plan_dt(value):
    """创作库哨兵 'cz' 与空值都视为「无发布日期」。"""
    if not value or value == "cz":
        return None
    return value


@router.get("")
def summary(
    scope: str = "all",
    account_key: str = "",
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    ideas = _collect(db, Idea, user, scope)
    productions = scope_filter(
        db.query(Production).options(selectinload(Production.stats)), Production, user, scope
    ).all()
    all_assets = _collect(db, Character, user, scope)
    # 三类资产共用 characters 表，分别统计
    characters = [c for c in all_assets if (c.asset_type or "character") == "character"]
    scene_assets = [c for c in all_assets if c.asset_type == "scene"]
    costume_assets = [c for c in all_assets if c.asset_type == "costume"]

    idea_counts = {"未使用": 0, "已排期": 0, "制作中": 0, "待发布": 0, "已完成": 0}
    idea_backup = 0
    # 内部状态沿用制作三态：制作中 / 待发布 / 已完成；兼容历史「已发布」
    prod_counts = {"制作中": 0, "待发布": 0, "已完成": 0, "已发布": 0}
    month_start = datetime.now().replace(day=1, hour=0, minute=0, second=0, microsecond=0)

    mine_productions = 0
    mine_published = 0
    mine_plays = 0

    for idea in ideas:
        idea_counts[idea.status] = idea_counts.get(idea.status, 0) + 1
        if idea.is_backup:
            idea_backup += 1

    for v in productions:
        prod_counts[v.status] = prod_counts.get(v.status, 0) + 1
        latest = _latest(v)
        if v.owner_id == user.id:
            mine_productions += 1
            if v.status in ("已发布", "已完成"):
                mine_published += 1
            if latest:
                mine_plays += latest.plays or 0

    # 人物使用排行（按绑定的制作记录数）
    usage = {}
    for link in db.query(ProductionCharacter).all():
        usage[link.character_id] = usage.get(link.character_id, 0) + 1
    char_rows = [
        {
            "id": c.id,
            "name": c.name,
            "production_count": usage.get(c.id, 0),
            "image_count": len(c.images),
        }
        for c in characters
    ]
    char_rows.sort(key=lambda x: x["production_count"], reverse=True)

    # 平台分布
    platform_counts = {}
    for v in productions:
        key = v.platform or "未标注"
        platform_counts[key] = platform_counts.get(key, 0) + 1

    # ---- 首页两条主线：制作排期趋势 / 账号发布数据趋势 ----
    trend_dates, trend_index = _trend_frame()
    schedule_trend = [
        {"date": d.strftime("%m-%d"), "planned": 0, "completed": 0, "published": 0}
        for d in trend_dates
    ]
    publish_trend = [
        {"date": d.strftime("%m-%d"), "plays": 0, "likes": 0, "count": 0}
        for d in trend_dates
    ]
    for idea in ideas:
        planned = _plan_dt(idea.planned_at)
        if not planned:
            continue
        idx = _bucket(schedule_trend, planned, trend_index)
        if idx is not None:
            schedule_trend[idx]["planned"] += 1
    for v in productions:
        for field, key in (("completed_at", "completed"), ("published_at", "published")):
            idx = _bucket(schedule_trend, getattr(v, field, None), trend_index)
            if idx is not None:
                schedule_trend[idx][key] += 1

    # 发布数据统一复用「数据中心」汇总口径：
    # - 同时纳入制作记录的最新快照与抖音采集行（此前首页只统计前者，漏掉全部采集数据）；
    # - 账号列表以「我的账号」中已添加的账号为基准，未录入作品的账号也动态展示；
    # - 隐藏/删除记录不计入 KPI，与数据中心保持一致。
    # account_key 形如 "id:3" / "name:账号名"，与数据中心下拉选择一致；为空表示全部账号。
    stats = publish_summary(scope=scope, account_key=account_key or "", db=db, user=user)
    totals = stats.get("total") or {}
    plays_total = int(totals.get("plays") or 0)
    likes_total = int(totals.get("likes") or 0)
    comments_total = int(totals.get("comments") or 0)
    shares_total = int(totals.get("shares") or 0)
    published_this_month = 0

    # 账号表现：以汇总返回的账号分组为准，按累计播放排序，空数据账号也保留
    ranking = []
    for group in stats.get("accounts") or []:
        if not group.get("name"):
            continue
        recorded = int(group.get("plays") or 0) + int(group.get("likes") or 0) + int(group.get("count") or 0)
        if recorded <= 0 and not group.get("is_registered"):
            continue
        ranking.append(
            {
                "key": group.get("key") or "",
                "name": group.get("name"),
                "avatar": group.get("avatar") or "",
                "plays": int(group.get("plays") or 0),
                "likes": int(group.get("likes") or 0),
                "count": int(group.get("count") or 0),
                "followers": int(group.get("followers") or 0),
                "is_registered": bool(group.get("is_registered")),
            }
        )
    ranking.sort(key=lambda x: x["plays"], reverse=True)
    # 账号下拉只列「我的账号」中已添加的账号；排行榜本身不截断，
    # 由前端固定展示前 N 条 + 弹窗查看全部，避免卡片随账号增加无限拉长。
    account_options = [
        {
            "key": g.get("key") or "",
            "name": g.get("name") or "",
            "avatar": g.get("avatar") or "",
        }
        for g in (stats.get("accounts") or [])
        if g.get("is_registered") and g.get("name")
    ]

    # 趋势图：按数据中心同一批正常记录的发布时间分桶，避免与 KPI 总量口径打架
    for item in stats.get("items") or []:
        if item.get("data_status") not in (None, "正常"):
            continue
        published_at = item.get("published_at")
        if published_at and published_at >= month_start:
            published_this_month += 1
        idx = _bucket(publish_trend, published_at, trend_index)
        if idx is not None:
            publish_trend[idx]["plays"] += int(item.get("plays") or 0)
            publish_trend[idx]["likes"] += int(item.get("likes") or 0)
            publish_trend[idx]["count"] += 1

    user_rows = db.query(User).all()
    user_names = {u.id: u.nickname or u.username for u in user_rows}
    user_colors = {u.id: u.tag_color for u in user_rows}

    upcoming = sorted(
        [i for i in ideas if i.status in ("已排期", "制作中")],
        key=lambda i: _plan_dt(i.planned_at) or i.created_at or datetime.max,
    )[:5]
    upcoming_ideas = [
        {
            "id": i.id,
            "title": i.title or "未命名创意",
            "status": i.status,
            "priority": i.priority or 2,
            "date": _plan_dt(i.planned_at).strftime("%m-%d") if _plan_dt(i.planned_at) else "待定",
            "owner": user_names.get(i.creator_id) or user_names.get(i.owner_id) or "未指定",
            "owner_color": user_colors.get(i.creator_id) or user_colors.get(i.owner_id) or "",
            "cover": i.cover or "",
        }
        for i in upcoming
    ]

    return {
        "idea_total": len(ideas),
        "idea_unused": idea_counts["未使用"],
        "idea_scheduled": idea_counts["已排期"],  # 前端展示为「已排期」
        "idea_backup": idea_backup,  # 备选标记数量
        "idea_counts": idea_counts,
        "schedule_total": idea_counts["已排期"] + idea_counts["制作中"],
        # 「已排期」状态已取消，该字段改按发布日期统计：已定发布日期的创意数（含各制作阶段）
        "schedule_pending": sum(1 for i in ideas if _plan_dt(i.planned_at) is not None),
        "schedule_in_progress": idea_counts["制作中"],
        "schedule_done": idea_counts["待发布"] + idea_counts["已完成"],
        "production_total": len(productions),
        "production_making": prod_counts["制作中"],
        # 待发布单独统计，不含「废弃」（废弃是独立状态，不计入待发布）
        "production_pending_release": prod_counts["待发布"],
        "production_done": prod_counts["待发布"] + prod_counts["已完成"],
        "production_published": prod_counts["已完成"] + prod_counts["已发布"],
        "character_total": len(characters),
        "asset_total": len(all_assets),
        "scene_total": len(scene_assets),
        "costume_total": len(costume_assets),
        "plays_total": plays_total,
        "likes_total": likes_total,
        "comments_total": comments_total,
        "shares_total": shares_total,
        "published_this_month": published_this_month,
        "production_counts": prod_counts,
        "platform_counts": platform_counts,
        "schedule_trend": schedule_trend,
        "publish_trend": publish_trend,
        "account_key": account_key or "",
        "account_options": account_options,
        "account_ranking": ranking,
        "upcoming_ideas": upcoming_ideas,
        "top_characters": [c for c in char_rows if c["production_count"]][:10],
        "mine": {
            "schedule_total": sum(1 for i in ideas if i.owner_id == user.id and i.status in ("已排期", "制作中")),
            "production_total": mine_productions,
            "published_total": mine_published,
            "plays_total": mine_plays,
        },
    }


@router.get("/creation-card")
def creation_card(
    creator_key: str = "",
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    """创作任务统计卡专用轻量接口：按创作者过滤欢迎条 / 视频制作排期模块。

    仅 statistics 创作任务使用创意的 creator_id（缺省回退 owner_id）与制作记录的 owner_id，
    与账号发布数据完全隔离；切换创作者不触发整页 /dashboard 请求。
    """
    ideas_all = _collect(db, Idea, user, "all")
    productions_all = _collect(db, Production, user, "all")

    user_rows = db.query(User).filter(User.is_active.is_(True)).all()
    user_names = {u.id: u.nickname or u.username for u in user_rows}
    user_colors = {u.id: u.tag_color for u in user_rows}
    relevant_ids = set()
    for i in ideas_all:
        if i.creator_id:
            relevant_ids.add(i.creator_id)
        if i.owner_id:
            relevant_ids.add(i.owner_id)
    for v in productions_all:
        if v.owner_id:
            relevant_ids.add(v.owner_id)
    creator_options = [
        {
            "key": f"id:{u.id}",
            "name": u.nickname or u.username,
            "avatar": u.avatar or "",
            "color": u.tag_color or "",
        }
        for u in sorted(user_rows, key=lambda x: x.id)
        if u.module_role == "production" or u.id in relevant_ids
    ]

    is_all = not creator_key or creator_key == "__all__"
    creator_id = None
    if not is_all and creator_key.startswith("id:"):
        try:
            creator_id = int(creator_key.split(":", 1)[1])
        except ValueError:
            creator_id = None
    if creator_id is not None and not any(c["key"] == creator_key for c in creator_options):
        legacy = db.query(User).get(creator_id)
        if legacy:
            creator_options.insert(
                0,
                {
                    "key": f"id:{legacy.id}",
                    "name": legacy.nickname or legacy.username,
                    "avatar": legacy.avatar or "",
                    "color": legacy.tag_color or "",
                },
            )

    ideas = (
        ideas_all
        if is_all
        else [
            i
            for i in ideas_all
            if i.creator_id == creator_id or (i.creator_id is None and i.owner_id == creator_id)
        ]
    )
    productions = (
        productions_all
        if is_all
        else [v for v in productions_all if v.owner_id == creator_id]
    )

    idea_counts = {"未使用": 0, "已排期": 0, "制作中": 0, "待发布": 0, "已完成": 0}
    for i in ideas:
        idea_counts[i.status] = idea_counts.get(i.status, 0) + 1
    prod_counts = {"制作中": 0, "待发布": 0, "已完成": 0, "已发布": 0, "废弃": 0}
    for v in productions:
        prod_counts[v.status] = prod_counts.get(v.status, 0) + 1

    trend_dates, trend_index = _trend_frame()
    schedule_trend = [
        {"date": d.strftime("%m-%d"), "planned": 0, "completed": 0, "published": 0}
        for d in trend_dates
    ]
    for i in ideas:
        idx = _bucket(schedule_trend, _plan_dt(i.planned_at), trend_index)
        if idx is not None:
            schedule_trend[idx]["planned"] += 1
    for v in productions:
        for field, key in (("completed_at", "completed"), ("published_at", "published")):
            idx = _bucket(schedule_trend, getattr(v, field, None), trend_index)
            if idx is not None:
                schedule_trend[idx][key] += 1

    upcoming = sorted(
        [i for i in ideas if i.status in ("已排期", "制作中")],
        key=lambda i: _plan_dt(i.planned_at) or i.created_at or datetime.max,
    )[:5]
    upcoming_ideas = [
        {
            "id": i.id,
            "title": i.title or "未命名创意",
            "status": i.status,
            "priority": i.priority or 2,
            "date": _plan_dt(i.planned_at).strftime("%m-%d") if _plan_dt(i.planned_at) else "待定",
            "owner": user_names.get(i.creator_id) or user_names.get(i.owner_id) or "未指定",
            "owner_color": user_colors.get(i.creator_id) or user_colors.get(i.owner_id) or "",
            "cover": i.cover or "",
        }
        for i in upcoming
    ]

    published = prod_counts["已完成"] + prod_counts["已发布"]
    hero = {
        "idea_unused": idea_counts["未使用"],
        "schedule_pending": sum(1 for i in ideas if _plan_dt(i.planned_at) is not None),
        "production_making": prod_counts["制作中"],
        "production_total": len(productions),
        "production_published": published,
        "is_all": is_all,
    }

    return {
        "creator_key": "" if is_all else creator_key,
        "is_all": is_all,
        "creators": creator_options,
        "hero": hero,
        "schedule_pending": hero["schedule_pending"],
        "production_making": prod_counts["制作中"],
        "production_pending_release": prod_counts["待发布"],
        "production_published": published,
        "schedule_trend": schedule_trend,
        "upcoming_ideas": upcoming_ideas,
    }


@router.get("/publish-card")
def publish_card(
    scope: str = "all",
    account_key: str = "",
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    """账号视频发布数据专用轻量接口：按「全部账号 / 单账号」返回 KPI / 趋势 / 账号排行。

    只统计与账号绑定的发布数据，不包含创作任务；切换账号时前端只调本接口。
    """
    accounts = sorted(_collect(db, PublishAccount, user, scope), key=lambda a: a.id)
    account_options = [
        {"key": f"id:{a.id}", "name": a.name or "", "avatar": a.avatar or ""}
        for a in accounts
        if a.name
    ]
    is_all = not account_key or account_key == "__all__"
    current_key = "" if is_all else account_key
    stats = publish_summary(scope=scope, account_key=current_key, db=db, user=user)
    group = next((g for g in stats.get("accounts") or [] if g.get("key") == current_key), None)
    totals = stats.get("total") or {}
    if is_all:
        # 全部账号：作品数 / 粉丝数汇总，头像留空由前端展示汇总图标
        registered = [g for g in stats.get("accounts") or [] if g.get("is_registered")]
        summary_group = {
            "name": f"{len(registered)} 个账号",
            "avatar": "",
            "count": sum(int(g.get("count") or 0) for g in registered),
            "followers": sum(int(g.get("followers") or 0) for g in registered),
        }
        group = summary_group

    # 账号表现 TOP：publish_summary 的账号分组始终是全量数据（不受 account_key 过滤影响）
    ranking = []
    for g in stats.get("accounts") or []:
        if not g.get("name"):
            continue
        recorded = int(g.get("plays") or 0) + int(g.get("likes") or 0) + int(g.get("count") or 0)
        if recorded <= 0 and not g.get("is_registered"):
            continue
        ranking.append(
            {
                "key": g.get("key") or "",
                "name": g.get("name"),
                "avatar": g.get("avatar") or "",
                "plays": int(g.get("plays") or 0),
                "likes": int(g.get("likes") or 0),
                "count": int(g.get("count") or 0),
                "followers": int(g.get("followers") or 0),
                "is_registered": bool(g.get("is_registered")),
            }
        )
    ranking.sort(key=lambda x: x["plays"], reverse=True)

    trend_dates, trend_index = _trend_frame()
    publish_trend = [
        {"date": d.strftime("%m-%d"), "plays": 0, "likes": 0, "count": 0}
        for d in trend_dates
    ]
    month_start = datetime.now().replace(day=1, hour=0, minute=0, second=0, microsecond=0)
    published_this_month = 0
    for item in stats.get("items") or []:
        if item.get("data_status") not in (None, "正常"):
            continue
        published_at = item.get("published_at")
        if published_at and published_at >= month_start:
            published_this_month += 1
        idx = _bucket(publish_trend, published_at, trend_index)
        if idx is not None:
            publish_trend[idx]["plays"] += int(item.get("plays") or 0)
            publish_trend[idx]["likes"] += int(item.get("likes") or 0)
            publish_trend[idx]["count"] += 1

    # 发布完成率只由账号筛选决定：制作记录按 publish_account_id 归属账号。
    # 与创作者筛选无关，避免创作任务的筛选影响该指标。
    account_id = None
    if not is_all and current_key.startswith("id:"):
        try:
            account_id = int(current_key.split(":", 1)[1])
        except ValueError:
            account_id = None
    account_productions = _collect(db, Production, user, scope)
    if account_id is not None:
        account_productions = [v for v in account_productions if v.publish_account_id == account_id]
    production_total = len(account_productions)
    production_published = sum(
        1 for v in account_productions if v.status in ("已完成", "已发布")
    )
    flow_rate = round(production_published / production_total * 100) if production_total else 0

    return {
        "account_key": current_key,
        "is_all": is_all,
        "flow_rate": flow_rate,
        "production_total": production_total,
        "production_published": production_published,
        "name": group.get("name") if group else "",
        "avatar": group.get("avatar") if group else "",
        "works": int(group.get("count") or 0) if group else 0,
        "followers": int(group.get("followers") or 0) if group else 0,
        "plays_total": int(totals.get("plays") or 0),
        "likes_total": int(totals.get("likes") or 0),
        "comments_total": int(totals.get("comments") or 0),
        "collects_total": int(totals.get("collects") or 0),
        "shares_total": int(totals.get("shares") or 0),
        "published_this_month": published_this_month,
        "publish_trend": publish_trend,
        "snapshot_count": sum(int(x["count"]) for x in publish_trend),
        "accounts": account_options,
        "account_ranking": ranking,
    }


# ---------------- 本周创作计划：账号 × 周一~周日 矩阵 ----------------

WEEK_NAMES = ["周一", "周二", "周三", "周四", "周五", "周六", "周日"]
WEEK_FULL = ["星期一", "星期二", "星期三", "星期四", "星期五", "星期六", "星期日"]


def _week_frame(week_offset: int = 0):
    """本周（周一为首）7 天日期轴。week_offset=0 本周，-1 上周，1 下周。"""
    today = datetime.now().date()
    monday = today - timedelta(days=today.weekday()) + timedelta(weeks=week_offset)
    dates = [monday + timedelta(days=i) for i in range(7)]
    return dates


def _plan_date(idea, production: Production):
    """计划日期口径：优先创意的计划发布日期 planned_at，其次制作完成/制作时间。"""
    if idea is not None:
        planned = _plan_dt(idea.planned_at)
        if planned:
            return planned.date()
    if production.published_at:
        return production.published_at.date()
    if production.completed_at:
        return production.completed_at.date()
    if production.produced_at:
        return production.produced_at.date()
    return None


@router.get("/weekly-plan")
def weekly_plan(
    week_offset: int = 0,
    scope: str = "all",
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    """首页「本周创作计划」：按发布账号 × 本周 7 天返回计划网格。

    - 已发布（已绑定发布数据）：封面取发布数据/制作记录的成片封面，状态「已发布」；
    - 其他状态：封面取创意视频封面，状态取制作状态（制作中/待发布/废弃）；
    - 应更新但未创建计划：状态「暂无更新计划」（is_expected=true）；
    - 非更新日：状态「无需更新」（is_expected=false）。
    """
    dates = _week_frame(week_offset)
    date_index = {d: i for i, d in enumerate(dates)}
    today = datetime.now().date()

    accounts = (
        scope_filter(db.query(PublishAccount), PublishAccount, user, scope)
        .filter(PublishAccount.status != "废弃")
        .order_by(PublishAccount.id.asc())
        .all()
    )
    account_ids = [a.id for a in accounts]
    # 最近发布日 + 手动覆盖标记：与「更新任务」共用 update_rhythm 统一口径
    latest_published = latest_publish_dates(db, account_ids)
    skip_dates, day_overrides = load_day_flags(db, account_ids)

    # 账号下的制作记录（未软删除），预加载创意与发布数据
    q = (
        db.query(Production)
        .options(
            selectinload(Production.idea),
            selectinload(Production.stats),
            selectinload(Production.owner),
        )
        .filter(Production.is_deleted.is_(False))
    )
    if account_ids:
        q = q.filter(Production.publish_account_id.in_(account_ids))
    else:
        q = q.filter(Production.id < 0)
    productions = q.all()

    # 每个账号 × 每天：先收集命中本周期的记录，后面按优先级挑一条
    buckets = {aid: [[] for _ in range(7)] for aid in account_ids}
    for p in productions:
        idea = p.idea
        d = _plan_date(idea, p)
        if d not in date_index:
            continue
        idx = date_index[d]
        status = p.status or "制作中"
        published = status == "已完成" or bool(p.published_video_id)
        # 已发布取成片封面（制作记录成片/发布数据），其他取创意视频封面
        if published:
            cover = p.cover or ""
        else:
            cover = (idea.cover if idea else "") or p.cover or ""
        buckets[p.publish_account_id][idx].append(
            {
                "date": d.strftime("%Y-%m-%d"),
                "status": "已发布" if published else status,
                "raw_status": status,
                "cover": cover,
                "title": (idea.title if idea else p.title) or "未命名视频",
                "production_id": p.id,
                "idea_id": idea.id if idea else None,
                "creator_id": p.owner_id,
                "creator_name": (p.owner.display_name if p.owner else "") or "未指定创作人",
            }
        )

    def _sorted(items):
        """同账号同日可存在多条计划：已发布优先，其次按制作记录 id 升序。"""
        items.sort(key=lambda x: (x["raw_status"] == "已完成", x["production_id"]))
        return items

    days = [
        {
            "date": d.strftime("%Y-%m-%d"),
            "weekday": WEEK_NAMES[i],
            "weekday_full": WEEK_FULL[i],
            "is_today": d == today,
        }
        for i, d in enumerate(dates)
    ]

    account_rows = []
    for a in accounts:
        rhythm = a.update_rhythm or "日更"
        cells = []
        for i in range(7):
            day = dates[i]
            day_key = (a.id, day.strftime("%Y-%m-%d"))
            # 统一口径：手动覆盖 > 改期 skip > rhythm + 最近发布日推算
            expected = is_expected_update(
                day, rhythm, latest_published.get(a.id), dates[0],
                day_key=day_key, skip_dates=skip_dates, day_overrides=day_overrides,
            )
            reason = expected_update_reason(day, rhythm, day_key, day_overrides, skip_dates)
            items = _sorted(buckets[a.id][i])
            # 手动设为「无需更新」的日期：即使创作库视频按制作时间回退命中该格，也不显示卡片
            if day_key in day_overrides and not day_overrides[day_key]:
                items = []
            if items:
                # 主卡片仍取排序后第一条，items 保留该格全部计划供前端堆叠展示
                cell = dict(items[0])
                cell["items"] = items
                cell["is_expected"] = expected
                cell["is_extra"] = not expected
                cell["reason"] = reason
                cells.append(cell)
            elif expected:
                cells.append(
                    {
                        "date": day.strftime("%Y-%m-%d"),
                        "status": "暂无更新计划",
                        "raw_status": "expected",
                        "cover": "",
                        "title": "",
                        "production_id": None,
                        "idea_id": None,
                        "is_expected": True,
                        "is_extra": False,
                        "items": [],
                        "reason": f"{rhythm}更新节点，尚未创建计划" if day_key not in day_overrides else reason,
                    }
                )
            else:
                cells.append(
                    {
                        "date": day.strftime("%Y-%m-%d"),
                        "status": "无需更新",
                        "raw_status": "idle",
                        "cover": "",
                        "title": "",
                        "production_id": None,
                        "idea_id": None,
                        "is_expected": False,
                        "is_extra": False,
                        "items": [],
                        "reason": reason,
                    }
                )
        account_rows.append(
            {
                "id": a.id,
                "name": a.name,
                "avatar": a.avatar or "",
                "update_rhythm": a.update_rhythm or "日更",
                "cells": cells,
            }
        )

    return {
        "week_start": dates[0].strftime("%Y-%m-%d"),
        "week_end": dates[-1].strftime("%Y-%m-%d"),
        "week_label": f"{dates[0].strftime('%m/%d')}-{dates[-1].strftime('%m/%d')}",
        # 上周只读、本周与下周可编辑；前端据此隐藏排期入口
        "editable": week_offset >= 0,
        "days": days,
        "accounts": account_rows,
    }


@router.get("/weekly-plan/candidates")
def weekly_plan_candidates(
    account_id: int,
    week_offset: int = 0,
    scope: str = "all",
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    """待排期选择窗口候选：该账号「本周已排期 + 创作库」的全部创意。"""
    dates = _week_frame(week_offset)
    start = datetime.combine(dates[0], time.min)
    end = datetime.combine(dates[-1] + timedelta(days=1), time.min)
    rows = (
        scope_filter(db.query(Idea), Idea, user, scope)
        .options(selectinload(Idea.creator), selectinload(Idea.category))
        .filter(
            Idea.is_deleted.is_(False),
            Idea.publish_account_id == account_id,
            or_(
                Idea.planned_at == "cz",
                and_(Idea.planned_at >= start, Idea.planned_at < end),
            ),
        )
        .all()
    )
    items = []
    for i in rows:
        planned = _plan_dt(i.planned_at)
        items.append(
            {
                "id": i.id,
                "title": i.title or "未命名创意",
                "cover": i.cover or "",
                "author": i.author or "",
                "status": i.status or "未使用",
                "is_library": i.planned_at == "cz",
                "planned_at": planned.strftime("%Y-%m-%d") if planned else None,
                "creator_name": i.creator.display_name if i.creator else "",
                "category_name": i.category.name if i.category else "",
            }
        )
    return items


@router.post("/weekly-plan/batch-arrange")
def weekly_batch_arrange(
    data: WeeklyBatchIn,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    """批量把候选创意排到所选日期：复用 arrange，保证日期/账号/创作人三处同步。"""
    if not data.idea_ids:
        return {"updated": 0}
    try:
        planned = datetime.strptime(data.planned_at, "%Y-%m-%d").replace(
            hour=23, minute=59, second=59
        )
    except ValueError:
        raise HTTPException(status_code=400, detail="日期格式应为 YYYY-MM-DD")
    updated = 0
    for idea_id in data.idea_ids:
        try:
            arrange_idea(
                idea_id,
                IdeaArrangeIn(planned_at=planned, publish_account_id=data.account_id),
                db,
                user,
            )
            updated += 1
        except HTTPException:
            continue
    return {"updated": updated}


@router.post("/weekly-plan/set-day")
def weekly_set_day(
    data: WeeklySetDayIn,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    """修改排期模式：手动指定账号某天是否更新（强制覆盖 rhythm）。

    设为「无需更新」时，把该账号该日已有的计划视频移回创作库（planned_at='cz'），
    不改创意状态、不删制作记录；设为「更新日」仅切换日期标记，不自动生成计划。
    """
    try:
        target = datetime.strptime(data.date, "%Y-%m-%d").date()
    except ValueError:
        raise HTTPException(status_code=400, detail="日期格式应为 YYYY-MM-DD")

    override = (
        db.query(AccountPlanDay)
        .filter(AccountPlanDay.account_id == data.account_id, AccountPlanDay.plan_date == data.date)
        .first()
    )
    if not override:
        override = AccountPlanDay(
            account_id=data.account_id, plan_date=data.date, want_update=data.want_update
        )
        db.add(override)
    else:
        override.want_update = data.want_update
        override.updated_at = datetime.now()

    reverted = 0
    if not data.want_update:
        # 该账号该日已有计划 → 回创作库
        next_day = target + timedelta(days=1)
        start = datetime.combine(target, time.min)
        end = datetime.combine(next_day, time.min)
        rows = (
            db.query(Idea)
            .filter(
                Idea.is_deleted.is_(False),
                Idea.publish_account_id == data.account_id,
                Idea.planned_at != "cz",
                Idea.planned_at >= start,
                Idea.planned_at < end,
            )
            .all()
        )
        for idea in rows:
            idea.planned_at = "cz"
            reverted += 1
    db.commit()
    return {"want_update": data.want_update, "reverted": reverted}


@router.get("/weekly-plan/detail")
def weekly_plan_detail(
    production_id: int,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    """排期详情四模块：参考视频 / 制作信息 / 发布信息 / 创作周期（只读）。"""
    p = (
        db.query(Production)
        .options(selectinload(Production.idea), selectinload(Production.owner))
        .filter(Production.id == production_id, Production.is_deleted.is_(False))
        .first()
    )
    if not p:
        raise HTTPException(status_code=404, detail="制作记录不存在")
    idea = p.idea
    planned = _plan_dt(idea.planned_at) if idea else None
    account = (
        db.query(PublishAccount).get(idea.publish_account_id)
        if idea and idea.publish_account_id
        else None
    )
    category = db.query(Category).get(idea.category_id) if idea and idea.category_id else None
    return {
        "reference": {
            "cover": (idea.cover if idea else "") or p.cover or "",
            "title": (idea.title if idea else "") or p.title or "",
            "tags": (idea.tags if idea else []) or [],
            "author": (idea.author if idea else "") or "",
            "published_at": (idea.published_at if idea else None) or None,
            "duration": (idea.duration if idea else None) or p.duration or None,
        },
        "production": {
            "creator_name": p.owner.display_name if p.owner else "",
            "creator_avatar": p.owner.avatar if p.owner else "",
            "category_name": category.name if category else "",
            "platform": p.platform or "",
            "status": p.status or "",
        },
        "publish": {
            "account_name": account.name if account else "",
            "account_avatar": account.avatar if account else "",
            "update_rhythm": (account.update_rhythm if account else "") or "日更",
            "planned_at": planned.strftime("%Y-%m-%d") if planned else None,
            "published_at": p.published_at,
        },
        "cycle": {
            "idea_at": idea.created_at if idea else None,
            "start_at": (idea.first_produced_at if idea else None) or p.produced_at,
            "complete_at": p.completed_at,
            "publish_at": p.published_at,
        },
    }
