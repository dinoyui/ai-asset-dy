"""发布账号：独立模块（从配置中心拆出）。

字段：账号名称 / 发布平台 / 平台账号 ID / 头像 / 标签 / 备注
      视频数量 / 获赞 / 粉丝（可由抖音采集通道自动回填，也可手工维护）
      状态（正常/搁置/废弃） / 更新节奏（日更/隔日更/周更） / 责任人（绑定创作者）
"""
from datetime import datetime, timedelta

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import or_
from sqlalchemy.orm import Session, joinedload

from ..auth import ensure_owner, get_current_user, require_create, require_permission, scope_filter
from ..database import get_db
from ..models import DouyinImport, Production, PublishAccount, PublishAccountSnapshot, User
from ..schemas import PublishAccountIn, PublishAccountOut, UpdateReminderOut
from ..tag_service import collect_tags
from ..update_rhythm import RHYTHM_INTERVALS, is_expected_update, latest_publish_dates, load_day_flags

router = APIRouter(prefix="/publish-accounts", tags=["publish-accounts"])

VALID_ACCOUNT_STATUS = {"正常", "搁置", "废弃"}
VALID_RHYTHM = {"日更", "隔日更", "周更"}
RHYTHM_DAYS = RHYTHM_INTERVALS


def _responsible_name(account: PublishAccount) -> str:
    if not account.responsible:
        return ""
    return account.responsible.nickname or account.responsible.username


def _responsible_color(account: PublishAccount) -> str:
    """责任人头像/标签色，取自用户全局配置 tag_color。"""
    return (account.responsible.tag_color if account.responsible else "") or ""


def _to_out(account: PublishAccount, user: User, latest=None, previous=None) -> PublishAccountOut:
    out = PublishAccountOut.model_validate(account)
    out.tags = list(account.tags or [])
    out.responsible_name = _responsible_name(account)
    out.responsible_color = _responsible_color(account)
    # 增量基准：优先用最新快照自带的 prev_*（首次更新也能算）；旧数据回退到倒数第二条快照
    if latest is not None:
        if getattr(latest, "prev_video_count", None) is not None:
            base = {
                "video_count": latest.prev_video_count or 0,
                "likes_count": latest.prev_likes_count or 0,
                "followers_count": latest.prev_followers_count or 0,
            }
        elif previous is not None:
            base = {
                "video_count": previous.video_count or 0,
                "likes_count": previous.likes_count or 0,
                "followers_count": previous.followers_count or 0,
            }
        else:
            base = None
        if base is not None:
            out.deltas = {
                "video_count": (account.video_count or 0) - base["video_count"],
                "likes_count": (account.likes_count or 0) - base["likes_count"],
                "followers_count": (account.followers_count or 0) - base["followers_count"],
            }
    return out


def _apply_in(db: Session, account: PublishAccount, data: PublishAccountIn):
    provided = data.model_fields_set
    for field in (
        "name", "platform", "account_id", "avatar", "note",
        "video_count", "likes_count", "followers_count", "douyin_uid", "sec_uid", "home_url",
        "status", "update_rhythm", "responsible_id",
    ):
        if field in provided:
            # 名称为空时保留原值，避免部分更新把账号名清空
            if field == "name" and not (data.name or "").strip():
                continue
            setattr(account, field, getattr(data, field))
    if "status" in provided and account.status not in VALID_ACCOUNT_STATUS:
        raise HTTPException(status_code=400, detail=f"无效账号状态: {account.status}")
    if "update_rhythm" in provided and account.update_rhythm not in VALID_RHYTHM:
        raise HTTPException(status_code=400, detail=f"无效更新节奏: {account.update_rhythm}")
    if "responsible_id" in provided and account.responsible_id:
        if not db.query(User).get(account.responsible_id):
            raise HTTPException(status_code=400, detail="责任人不存在")
    if "tags" in provided:
        account.tags = list(data.tags or [])
    account.updated_at = datetime.now()


def _snapshot_bases(db: Session, account_ids: list[int]) -> dict:
    """批量取每个账号的最新快照与倒数第二条快照。

    返回 ``{account_id: (latest, previous)}``；最新快照自带 prev_* 时即为增量基准，
    否则回退用倒数第二条（兼容历史库）。一次查询避免 N+1。
    """
    if not account_ids:
        return {}
    rows = (
        db.query(PublishAccountSnapshot)
        .filter(PublishAccountSnapshot.account_id.in_(account_ids))
        .order_by(
            PublishAccountSnapshot.account_id.asc(),
            PublishAccountSnapshot.snapshot_at.desc(),
            PublishAccountSnapshot.id.desc(),
        )
        .all()
    )
    result = {}
    for row in rows:
        entry = result.setdefault(row.account_id, [None, None])
        if entry[0] is None:
            entry[0] = row
        elif entry[1] is None:
            entry[1] = row
    return result


@router.get("", response_model=list[PublishAccountOut])
def list_accounts(
    keyword: str = "",
    platform: str = "",
    scope: str = "all",
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    q = db.query(PublishAccount).options(joinedload(PublishAccount.responsible))
    q = scope_filter(q, PublishAccount, user, scope)
    if keyword:
        like = f"%{keyword}%"
        q = q.filter(
            or_(
                PublishAccount.name.like(like),
                PublishAccount.account_id.like(like),
                PublishAccount.note.like(like),
            )
        )
    if platform:
        q = q.filter(PublishAccount.platform == platform)
    rows = q.order_by(PublishAccount.id.desc()).all()
    bases = _snapshot_bases(db, [a.id for a in rows])
    result = []
    for a in rows:
        latest, previous = bases.get(a.id, (None, None))
        result.append(_to_out(a, user, latest, previous))
    return result


@router.get("/creators", response_model=list[dict])
def list_creators(
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    """责任人下拉：仅「创作」角色的活跃成员，登录用户均可读取。"""
    rows = (
        db.query(User)
        .filter(User.is_active.is_(True), User.module_role == "production")
        .order_by(User.id.asc())
        .all()
    )
    return [
        {
            "id": u.id,
            "display_name": u.nickname or u.username,
            "role": u.role,
            "tag_color": u.tag_color or "",
        }
        for u in rows
    ]


@router.get("/reminders", response_model=list[UpdateReminderOut])
def account_reminders(
    scope: str = "all",
    only_due: bool = False,
    responsible_only: bool = False,
    two_day: bool = False,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    """更新提醒：今天 / 明天的更新任务 + 逾期漏更。

    判定口径与首页「本周创作计划」完全一致（共用 app.update_rhythm）：
    账号更新频率不变；未手动改动的日期按「更新频率 + 最近发布日」推算，
    手动设为无需更新 / 改期跳过的日期不再产生任务，手动设为更新日的日期即使非节奏节点也提醒。
    默认每个账号只返回最近一个节点；``two_day=1`` 时展开今明两天全部节点，
    逾期节点合并为一条「漏更」。仅统计「正常」账号，搁置 / 废弃不参与。
    ``responsible_only=1`` 时只返回当前登录用户为责任人的账号，用于页头消息面板。
    """
    q = db.query(PublishAccount).options(joinedload(PublishAccount.responsible))
    q = q.filter(PublishAccount.status == "正常")
    if responsible_only:
        # 「我的提醒」按责任人归属，不按创建人归属；否则非管理员会漏掉自己负责的账号
        q = q.filter(PublishAccount.responsible_id == user.id)
    else:
        q = scope_filter(q, PublishAccount, user, scope)
    accounts = q.all()

    # 与「本周创作计划」共用 update_rhythm 统一口径：
    # 最近发布日 + 手动覆盖（强制更新 / 无需更新）+ 改期跳过标记，避免两处口径打架。
    account_ids = [a.id for a in accounts]
    latest_dates = latest_publish_dates(db, account_ids)
    skip_dates, day_overrides = load_day_flags(db, account_ids)

    today = datetime.now().date()
    tomorrow = today + timedelta(days=1)
    monday = today - timedelta(days=today.weekday())  # 从未发布时的推算锚点，与周计划一致
    result = []
    for account in accounts:
        base_fields = dict(
            account_id=account.id,
            account_name=account.name,
            platform=account.platform or "",
            avatar=account.avatar or "",
            status=account.status or "正常",
            responsible_id=account.responsible_id,
            responsible_name=_responsible_name(account),
            responsible_color=_responsible_color(account),
        )
        # 抖音账号离线：自动更新会跳过，页头消息优先提示重新扫码，不再重复提示排期
        is_douyin = (
            "抖音" in (account.platform or "")
            or bool(account.douyin_uid)
            or bool(account.sec_uid)
            or "douyin.com" in (account.home_url or "")
        )
        if is_douyin and account.douyin_login_status != "已登录":
            result.append(
                UpdateReminderOut(
                    **base_fields,
                    update_rhythm=account.update_rhythm or "日更",
                    last_published_at=None,
                    due_date=today.isoformat(),
                    task_label="离线",
                    days_since=-1,
                    due_in_days=0,
                    is_due=True,
                    reason="账号离线，自动更新已跳过，请重新扫码登录",
                    kind="offline",
                    is_offline=True,
                )
            )
            continue

        rhythm = account.update_rhythm or "日更"
        interval = RHYTHM_DAYS.get(rhythm, 1)
        last_day = latest_dates.get(account.id)
        last = datetime.combine(last_day, datetime.min.time()) if last_day else None
        days_since = max((today - last_day).days, 0) if last_day else -1
        # 逐日按统一口径判定今明两天是否应更新；手动覆盖 / 改期 skip 直接体现在结果里
        due_dates = []
        for day in (today, tomorrow):
            day_key = (account.id, day.isoformat())
            if is_expected_update(
                day, rhythm, last_day, monday,
                day_key=day_key, skip_dates=skip_dates, day_overrides=day_overrides,
            ):
                due_dates.append(day)
        # 逾期漏更：从最近发布日往后找最近一个「应更新但早于今天」的节点，合并为一条
        if last_day:
            for back in range(1, 60):
                day = today - timedelta(days=back)
                if day <= last_day:
                    break
                day_key = (account.id, day.isoformat())
                if is_expected_update(
                    day, rhythm, last_day, monday,
                    day_key=day_key, skip_dates=skip_dates, day_overrides=day_overrides,
                ):
                    due_dates.insert(0, day)
                    break
        if not two_day:
            due_dates = due_dates[:1]  # 消息面板仍按账号只显示最近一个节点
        for due_date in due_dates:
            due_in = (due_date - today).days
            if due_date < today:
                task_label, kind = "漏更", "overdue"
            elif due_date == today:
                task_label, kind = "今天", "today"
            elif due_date == tomorrow:
                task_label, kind = "明天", "tomorrow"
            else:
                continue  # 更远的任务不提醒
            day_key = (account.id, due_date.isoformat())
            if day_key in day_overrides:
                reason = "手动设为更新日" if day_overrides[day_key] else "手动设为无需更新"
            elif day_key in skip_dates:
                reason = "该日已取消排期"
            elif days_since < 0:
                reason = "从未发布，今天应更新"
            elif kind == "overdue":
                reason = f"已 {days_since} 天未更新（{rhythm}），漏更"
            elif kind == "today":
                reason = f"{rhythm}更新节点已到"
            else:
                reason = f"明天到期（{rhythm}）"
            result.append(
                UpdateReminderOut(
                    **base_fields,
                    update_rhythm=rhythm,
                    last_published_at=last,
                    due_date=due_date.isoformat(),
                    task_label=task_label,
                    days_since=days_since,
                    due_in_days=due_in,
                    is_due=due_date <= today,
                    reason=reason,
                    kind=kind,
                    is_offline=False,
                )
            )
    # 待更新日期近的排前面；同日离线账号优先处理
    result.sort(key=lambda r: (r.due_date, not r.is_offline, r.account_id, r.update_rhythm))
    return result


@router.post("", response_model=PublishAccountOut)
def create_account(
    data: PublishAccountIn,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    require_create(user)
    require_permission(user, "publish-accounts.create", db)
    name = (data.name or "").strip()
    if not name:
        raise HTTPException(status_code=400, detail="账号名称不能为空")
    account = PublishAccount(owner_id=user.id)
    _apply_in(db, account, data)
    account.name = name
    db.add(account)
    db.flush()
    collect_tags(db, account.tags)
    db.commit()
    db.refresh(account)
    return _to_out(account, user)


@router.get("/{account_id}", response_model=PublishAccountOut)
def get_account(
    account_id: int,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    account = db.query(PublishAccount).get(account_id)
    if not account:
        raise HTTPException(status_code=404, detail="发布账号不存在")
    return _to_out(account, user)


@router.put("/{account_id}", response_model=PublishAccountOut)
def update_account(
    account_id: int,
    data: PublishAccountIn,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    account = db.query(PublishAccount).get(account_id)
    if not account:
        raise HTTPException(status_code=404, detail="发布账号不存在")
    # 责任人与更新周期由所有成员维护，不再限制创建者归属或模块编辑权限
    _apply_in(db, account, data)
    collect_tags(db, account.tags)
    db.commit()
    db.refresh(account)
    return _to_out(account, user)


@router.delete("/{account_id}")
def delete_account(
    account_id: int,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    account = db.query(PublishAccount).get(account_id)
    if not account:
        raise HTTPException(status_code=404, detail="发布账号不存在")
    ensure_owner(account, user, "删除")
    require_permission(user, "publish-accounts.delete", db)
    used = db.query(Production).filter(Production.publish_account_id == account_id).count()
    if used:
        raise HTTPException(
            status_code=400, detail=f"该发布账号下有 {used} 条关联记录，无法删除"
        )
    # 历史快照随账号一起清理，避免留下孤立记录
    db.query(PublishAccountSnapshot).filter(PublishAccountSnapshot.account_id == account_id).delete()
    db.delete(account)
    db.commit()
    return {"ok": True}


@router.get("/{account_id}/videos")
def account_videos(
    account_id: int,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    """该账号下的视频记录，用于账号详情抽屉。"""
    account = db.query(PublishAccount).get(account_id)
    if not account:
        raise HTTPException(status_code=404, detail="发布账号不存在")
    rows = (
        db.query(Production)
        .filter(Production.publish_account_id == account_id)
        .order_by(Production.published_at.desc().nullslast(), Production.id.desc())
        .all()
    )
    return {
        "items": [
            {
                "id": p.id,
                "title": p.title or "",
                "cover": p.cover or "",
                "tags": list(p.tags or []),
                "video_file": p.video_file or "",
                "publish_platform": p.publish_platform or "",
                "published_at": p.published_at,
                "status": p.status,
            }
            for p in rows
        ],
        "total": len(rows),
    }
