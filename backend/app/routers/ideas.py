"""创意库：创作流程第 1 步，负责收集创意视频并承载全流程状态。"""
import re
from datetime import datetime, timedelta
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import or_
from sqlalchemy.orm import Session, joinedload

from ..auth import (
    get_current_user,
    has_permission,
    require_create,
    require_permission,
    scope_filter,
)
from ..database import get_db
from ..douyin import parse_share_text
from ..models import (
    AccountSkipDate,
    Idea,
    IdeaComment,
    Production,
    ProductionAsset,
    ProductionCharacter,
    PublishAccount,
    PublishStat,
    User,
    VoteRecord,
)
from ..schemas import (
    IdeaArrangeIn,
    IdeaCommentIn,
    IdeaCommentOut,
    IdeaDetailOut,
    IdeaIn,
    ParseResultOut,
    ScheduleIn,
    ShareTextIn,
    StatusUpdate,
)
from ..tag_service import collect_tags, drop_tags

router = APIRouter(prefix="/ideas", tags=["ideas"])


def _vote_config(db: Session) -> dict:
    """读取投票规则配置，缺省每人每天 5 票。"""
    try:
        from .settings import _all_settings

        cfg = _all_settings(db).get("vote") or {}
        limit = int(cfg.get("daily_limit", 5))
    except Exception:
        limit = 5
    return {"daily_limit": max(0, limit)}


def _today_start() -> datetime:
    now = datetime.now()
    return now.replace(hour=0, minute=0, second=0, microsecond=0)


def _votes_today(db: Session, user_id: int) -> int:
    """统计当前用户今日有效投票数（按记录时间，取消的不计）。"""
    return (
        db.query(VoteRecord)
        .filter(
            VoteRecord.user_id == user_id,
            VoteRecord.active.is_(True),
            VoteRecord.created_at >= _today_start(),
        )
        .count()
    )


def _owner_name(idea: Idea) -> str:
    if not idea.owner:
        return "未归属"
    return idea.owner.nickname or idea.owner.username


def _tag_color(user: User) -> Optional[str]:
    return user.tag_color if user else None


def _to_detail(
    idea: Idea,
    user: User,
    db: Session,
    vote_cfg: dict = None,
    used_today: int = None,
) -> IdeaDetailOut:
    out = IdeaDetailOut(
        id=idea.id,
        title=idea.title or "",
        cover=idea.cover or "",
        category_id=idea.category_id,
        category_name=idea.category.name if idea.category else None,
        douyin_url=idea.douyin_url or "",
        video_id=idea.video_id or "",
        share_text=idea.share_text or "",
        author=idea.author or "",
        tags=idea.tags or [],
        status=idea.status or "未使用",
        is_backup=bool(idea.is_backup),
        remark=idea.remark or "",
        play_count=idea.play_count or 0,
        like_count=idea.like_count or 0,
        comment_count=idea.comment_count or 0,
        collect_count=idea.collect_count or 0,
        share_count=idea.share_count or 0,
        duration=idea.duration,
        published_at=idea.published_at,
        priority=idea.priority or 2,
        planned_at=idea.planned_at,
        first_produced_at=idea.first_produced_at,
        created_at=idea.created_at,
        updated_at=idea.updated_at,
    )
    # 关联制作：按 idea_id 直接查找来源制作记录（排除已软删除的记录）
    production = (
        db.query(Production)
        .filter(Production.idea_id == idea.id, Production.is_deleted.is_(False))
        .order_by(Production.id.desc())
        .first()
    )
    if production:
        out.production_id = production.id
        out.production_title = production.title
        out.production_status = production.status
        out.completed_at = production.completed_at
    # 删除前置校验：已进入制作/发布流程的创意不能删除（前两个流程页面一致拦截）
    if production:
        out.can_delete = False
        out.delete_blocked_reason = "已进入视频创作，无法删除"
    elif (idea.status or "") in ("制作中", "待发布", "已完成"):
        out.can_delete = False
        out.delete_blocked_reason = "该创意已进入制作或发布流程，无法删除"
    out.owner_id = idea.owner_id
    out.owner_name = _owner_name(idea)
    out.owner_color = _tag_color(idea.owner)
    out.is_owner = idea.owner_id == user.id
    # 点赞投票：票数 / 当前用户是否已投 / 投票人昵称
    voter_ids = list(idea.voter_ids or [])
    out.votes = len(voter_ids)
    out.voted = user.id in voter_ids
    if voter_ids:
        voters = db.query(User).filter(User.id.in_(voter_ids)).all()
        out.voter_names = [v.display_name for v in voters]
    # 认领标记：废弃 want_ids，仅保留字段兼容（恒为空），前端不再展示认领交互
    want_ids = list(idea.want_ids or [])
    out.wants = len(want_ids)
    out.wanted = user.id in want_ids
    if want_ids:
        wanters = db.query(User).filter(User.id.in_(want_ids)).all()
        out.want_names = [w.display_name for w in wanters]
    # 创作人 = 负责制作视频的人（独立字段 creator_id，与提交人 owner_id 区分）
    out.creator_id = idea.creator_id
    if idea.creator_id:
        creator = db.query(User).get(idea.creator_id)
        out.creator_name = creator.display_name if creator else None
        out.creator_color = _tag_color(creator)
        out.creator_avatar = creator.avatar or "" if creator else ""
    # 计划发布账号：头像/名称/频率供创意灵感展示，首页排期也按此字段归集
    out.publish_account_id = idea.publish_account_id
    if idea.publish_account_id:
        account = db.query(PublishAccount).get(idea.publish_account_id)
        if account:
            out.publish_account_name = account.name
            out.publish_account_avatar = account.avatar or ""
            out.publish_account_rhythm = account.update_rhythm or "日更"
    # 认领权限保留字段兼容，恒为 False（认领机制已废弃）
    out.can_want = False
    out.can_assign = False
    # 状态/创作安排编辑权限：归属人或超管
    out.can_arrange = (idea.owner_id == user.id) or user.role == "admin"
    # 评论条数（系统内讨论，与抖音视频数据的评论数分开统计）
    out.comment_total = db.query(IdeaComment).filter(IdeaComment.idea_id == idea.id).count()
    # 投票规则：上限与今日已用（列表场景由调用方预取，避免逐行查询）
    cfg = vote_cfg if vote_cfg is not None else _vote_config(db)
    used = _votes_today(db, user.id) if used_today is None else used_today
    out.vote_daily_limit = cfg["daily_limit"]
    out.vote_used_today = used
    out.vote_exhausted = used >= cfg["daily_limit"]
    return out


def _apply_in(db: Session, idea: Idea, data: IdeaIn):
    provided = data.model_fields_set

    video_id = ""
    if "douyin_url" in provided:
        m = re.search(r"/video/(\d+)", data.douyin_url or "")
        if m:
            video_id = m.group(1)
    if not video_id and "video_id" in provided:
        video_id = (data.video_id or "").strip()
    if not video_id and "douyin_url" not in provided and "video_id" not in provided:
        video_id = idea.video_id or ""

    old_tags = list(idea.tags or [])
    # planned_at 是「计划发布日期」，只在创作计划（/arrange、/cancel-plan、
    # 兼容旧接口 /schedule）中写入；创意编辑、状态流转一律不碰，避免被其他位置干扰。
    for field in (
        "title", "cover", "category_id", "douyin_url", "share_text", "author", "remark",
        "play_count", "like_count", "comment_count", "collect_count", "share_count",
        "duration", "published_at", "priority",
        "creator_id", "is_backup",
    ):
        if field in provided:
            setattr(idea, field, getattr(data, field))
    # 视频数据不允许负数（新对象入库前默认值为 None，这里统一兜底为 0）
    for field in ("play_count", "like_count", "comment_count", "collect_count", "share_count"):
        value = getattr(idea, field, None)
        if value is None or value < 0:
            setattr(idea, field, 0)
    # 时长为负或无意义时清空
    if getattr(idea, "duration", None) is not None and idea.duration < 0:
        idea.duration = None
    if "tags" in provided:
        idea.tags = list(data.tags or [])
    idea.video_id = video_id
    idea.updated_at = datetime.now()

    # 标签库：新增标签自动登记，移除的标签扣减引用
    if "tags" in provided:
        collect_tags(db, idea.tags)
        removed = [t for t in old_tags if t not in (idea.tags or [])]
        if removed:
            drop_tags(db, removed)

    # 同一抖音视频不重复收集
    if idea.video_id:
        dup_q = db.query(Idea).filter(
            Idea.video_id == idea.video_id, Idea.is_deleted.is_(False)
        )
        if idea.id:
            dup_q = dup_q.filter(Idea.id != idea.id)
        dup = dup_q.first()
        if dup:
            raise HTTPException(
                status_code=400,
                detail=f"该抖音视频已存在于创意「{dup.title or '未命名'}」中，无需重复收集",
            )


@router.get("", response_model=list[IdeaDetailOut])
def list_ideas(
    keyword: str = "",
    status: str = "",
    scope: str = "all",
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    q = db.query(Idea).options(joinedload(Idea.owner))
    # 软删除：隐藏记录不出现在任何列表
    q = q.filter(Idea.is_deleted.is_(False))
    if scope == "planned":
        # 我的计划：创作人是自己（creator_id），与提交人（owner_id）区分
        q = q.filter(Idea.creator_id == user.id)
    else:
        q = scope_filter(q, Idea, user, scope)
    if keyword:
        like = f"%{keyword}%"
        q = q.filter(
            or_(
                Idea.title.like(like),
                Idea.author.like(like),
                Idea.remark.like(like),
                Idea.douyin_url.like(like),
                Idea.share_text.like(like),
            )
        )
    if status:
        q = q.filter(Idea.status == status)
    # 创意列表按提交时间倒序，同时间按 id 倒序保持稳定
    rows = q.order_by(Idea.created_at.desc(), Idea.id.desc()).all()
    cfg = _vote_config(db)
    used = _votes_today(db, user.id)
    return [_to_detail(i, user, db, vote_cfg=cfg, used_today=used) for i in rows]


@router.post("", response_model=IdeaDetailOut)
def create_idea(
    data: IdeaIn,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    require_create(user)
    require_permission(user, "ideas.create", db)
    idea = Idea(owner_id=user.id, status="未使用")
    _apply_in(db, idea, data)
    db.add(idea)
    db.commit()
    db.refresh(idea)
    return _to_detail(idea, user, db)


def _mark_duplicate(result: dict, db: Session, exclude_id: int | None = None) -> dict:
    """按抖音视频 ID 标记解析结果是否已收集过，供前端在保存前即时提示。

    短链展开失败时 video_id 为空，此时不判重（创建接口仍按可用 ID 兜底判重）。
    """
    video_id = (result.get("video_id") or "").strip()
    result["duplicate_id"] = None
    result["duplicate_title"] = ""
    if not video_id:
        return result
    q = db.query(Idea).filter(Idea.video_id == video_id, Idea.is_deleted.is_(False))
    if exclude_id:
        q = q.filter(Idea.id != exclude_id)
    dup = q.first()
    if dup:
        result["duplicate_id"] = dup.id
        result["duplicate_title"] = dup.title or "未命名"
    return result


def _fetch_video_data(target: str):
    """抓取单条作品的详情数据；失败返回 None（不阻塞解析流程）。"""
    try:
        from ..douyin_collector import fetch_video

        return fetch_video(target, channel="auto")
    except Exception:
        return None


def _merge_fetched(result: dict, fetched: dict) -> None:
    """把采集结果合并进解析结果，仅覆盖有值的字段。"""
    if fetched.get("title"):
        result["title"] = fetched["title"]
    if fetched.get("tags"):
        result["tags"] = fetched["tags"]
    if fetched.get("author"):
        result["author"] = fetched["author"]
    if fetched.get("author_id"):
        result["author_id"] = fetched["author_id"]
    if fetched.get("cover"):
        result["cover"] = fetched["cover"]
    if fetched.get("video_id"):
        result["video_id"] = fetched["video_id"]
    result["play_count"] = int(fetched.get("plays") or 0)
    result["like_count"] = int(fetched.get("likes") or 0)
    result["comment_count"] = int(fetched.get("comments") or 0)
    result["collect_count"] = int(fetched.get("collects") or 0)
    result["share_count"] = int(fetched.get("shares") or 0)
    # 时长：采集器已换算为秒
    duration = fetched.get("duration")
    if duration is not None:
        try:
            duration = float(duration)
            result["duration"] = duration if duration > 0 else None
        except (TypeError, ValueError):
            result["duration"] = None
    # 发布时间：抖音 create_time 为秒级 Unix 时间戳
    create_time = fetched.get("create_time")
    if create_time:
        try:
            result["published_at"] = datetime.fromtimestamp(int(create_time))
        except (TypeError, ValueError, OSError, OverflowError):
            result["published_at"] = None


def _repair_idea_from_fetched(idea: Idea, fetched: dict) -> None:
    """用采集结果补齐历史创意缺失的视频数据（统计值覆盖，文本仅在为空时补）。"""
    if not idea.cover and fetched.get("cover"):
        idea.cover = fetched["cover"]
    if not (idea.author or "").strip() and fetched.get("author"):
        idea.author = fetched["author"]
    if not (idea.title or "").strip() and fetched.get("title"):
        idea.title = fetched["title"]
    if not idea.duration and fetched.get("duration"):
        try:
            idea.duration = float(fetched["duration"])
        except (TypeError, ValueError):
            pass
    if not idea.published_at and fetched.get("create_time"):
        try:
            idea.published_at = datetime.fromtimestamp(int(fetched["create_time"]))
        except (TypeError, ValueError, OSError, OverflowError):
            pass
    idea.play_count = int(fetched.get("plays") or 0)
    idea.like_count = int(fetched.get("likes") or 0)
    idea.comment_count = int(fetched.get("comments") or 0)
    idea.collect_count = int(fetched.get("collects") or 0)
    idea.share_count = int(fetched.get("shares") or 0)
    idea.updated_at = datetime.now()


@router.post("/parse", response_model=ParseResultOut)
def parse_idea(
    payload: ShareTextIn,
    expand: bool | None = None,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    """解析抖音链接/分享文案，供创意库新建时使用。

    解析出链接后自动抓取作者、封面与视频数据；抓取失败时优雅降级，
    仍返回文本解析结果并提示手工补充，不阻塞收集流程。
    同时按抖音视频 ID 判重，命中时通过 duplicate_id / duplicate_title 返回提示。
    """
    # expand 优先取 query 参数（兼容 ?expand=false 跳过外网），其次取 body
    do_expand = payload.expand if expand is None else expand
    result = parse_share_text(payload.text, expand=do_expand)
    result.setdefault("author_id", "")
    result.setdefault("cover", "")
    result.setdefault("play_count", 0)
    result.setdefault("like_count", 0)
    result.setdefault("comment_count", 0)
    result.setdefault("collect_count", 0)
    result.setdefault("share_count", 0)
    result.setdefault("duration", None)
    result.setdefault("published_at", None)
    result["fetch_status"] = "manual"

    target = result.get("url") or ""
    # 抓不抓取都要先判重：video_id 来自分享文案本身，解析阶段即可确定。
    _mark_duplicate(result, db, exclude_id=payload.exclude_id)
    if result.get("duplicate_id"):
        # 命中已收集：用库里的记录回填，前端不会看到一排 0。
        dup = db.query(Idea).get(result["duplicate_id"])
        if dup:
            if dup.title:
                result["title"] = dup.title
            result["cover"] = dup.cover or ""
            result["author"] = dup.author or ""
            if dup.video_id:
                result["video_id"] = dup.video_id
            result["play_count"] = dup.play_count or 0
            result["like_count"] = dup.like_count or 0
            result["comment_count"] = dup.comment_count or 0
            result["collect_count"] = dup.collect_count or 0
            result["share_count"] = dup.share_count or 0
            result["duration"] = dup.duration
            result["published_at"] = dup.published_at
            has_stats = any(
                (dup.like_count, dup.comment_count, dup.collect_count, dup.share_count)
            )
            if has_stats:
                result["fetch_status"] = "auto"
            else:
                # 历史数据修复：已收集但缺视频数据时，顺手抓一次并回写该创意。
                fetched = (
                    _fetch_video_data(target)
                    if payload.auto_fetch and do_expand and target
                    else None
                )
                if fetched:
                    _repair_idea_from_fetched(dup, fetched)
                    db.commit()
                    _merge_fetched(result, fetched)
                    result["fetch_status"] = "auto"
                    result["message"] = "该视频已收集，已补齐其视频数据"
                    _mark_duplicate(result, db, exclude_id=payload.exclude_id)
                    return result
                result["message"] = "该视频已收集，但视频数据仍未获取，请稍后重试"
                return result
        result["message"] = "该视频已收集，无需重复抓取视频数据"
        return result

    if not payload.auto_fetch or not do_expand or not target:
        return result

    fetched = _fetch_video_data(target)

    if fetched:
        # 详情接口返回的字段更准，覆盖文本解析的占位值
        _merge_fetched(result, fetched)
        result["fetch_status"] = "auto"
        result["message"] = "已自动获取作者、封面、发布时间、时长与视频数据，可手动调整"
    else:
        result["message"] = (result.get("message") or "") + "；自动抓取未成功，作者/封面/数据请手动补充"

    # 详情接口可能给出更准的 video_id，覆盖后重新判重
    _mark_duplicate(result, db, exclude_id=payload.exclude_id)
    return result


@router.get("/assignees", response_model=list[dict])
def list_assignees(
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    """「我想做」指定认领人的候选成员（仅创作角色，超管可用）。"""
    require_permission(user, "ideas.want.assign", db)
    rows = (
        db.query(User)
        .filter(User.is_active.is_(True), User.module_role == "production")
        .order_by(User.id.asc())
        .all()
    )
    return [
        {"id": u.id, "display_name": u.nickname or u.username, "role": u.role}
        for u in rows
    ]


@router.get("/creator-options", response_model=list[dict])
def list_creator_options(
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    """创作计划弹窗的制作人候选：仅「创作」角色的活跃成员，带头像供下拉展示。"""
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
            "avatar": u.avatar or "",
        }
        for u in rows
    ]


@router.get("/{idea_id}", response_model=IdeaDetailOut)
def get_idea(
    idea_id: int,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    idea = db.query(Idea).get(idea_id)
    if not idea:
        raise HTTPException(status_code=404, detail="创意不存在")
    return _to_detail(idea, user, db)


@router.post("/{idea_id}/vote", response_model=IdeaDetailOut)
def toggle_vote(
    idea_id: int,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    """点赞投票：同一用户再次点击则取消（一人一票，可撤销）。

    任何登录用户均可投票，不要求 create 权限；仅创意归属/可见性由列表层面控制。
    投票规则：每人每天投票次数上限由「配置中心 → 投票规则」决定；取消投票不占用次数。
    """
    require_permission(user, "ideas.vote", db)
    idea = db.query(Idea).get(idea_id)
    if not idea:
        raise HTTPException(status_code=404, detail="创意不存在")
    voter_ids = list(idea.voter_ids or [])
    cfg = _vote_config(db)
    if user.id in voter_ids:
        # 取消投票：删除当天的有效记录，释放一次投票额度（不留残余记录污染基线）
        voter_ids.remove(user.id)
        record = (
            db.query(VoteRecord)
            .filter(VoteRecord.idea_id == idea_id, VoteRecord.user_id == user.id, VoteRecord.active.is_(True))
            .order_by(VoteRecord.id.desc())
            .first()
        )
        if record:
            db.delete(record)
    else:
        used = _votes_today(db, user.id)
        if used >= cfg["daily_limit"]:
            raise HTTPException(
                status_code=400,
                detail=f"今日投票次数已达上限（{cfg['daily_limit']} 次），明天再来吧",
            )
        voter_ids.append(user.id)
        db.add(VoteRecord(idea_id=idea_id, user_id=user.id, active=True, created_at=datetime.now()))
    idea.voter_ids = voter_ids
    idea.updated_at = datetime.now()
    db.commit()
    db.refresh(idea)
    return _to_detail(idea, user, db, vote_cfg=cfg, used_today=_votes_today(db, user.id))


@router.post("/{idea_id}/want", response_model=IdeaDetailOut)
def toggle_want(
    idea_id: int,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    """「我想做」认领：仅创作者角色可自助认领/取消。

    与点赞投票不同：
    - 不占用每日投票额度，也不受投票次数上限限制
    - 只做标记，不改变流程状态（与「排期」操作互不影响）
    - 单人认领：一条创意同一时间只归属一名创作者，已被他人认领时不可再认领
    """
    require_permission(user, "ideas.want", db)
    idea = db.query(Idea).get(idea_id)
    if not idea:
        raise HTTPException(status_code=404, detail="创意不存在")
    want_ids = list(idea.want_ids or [])
    if user.id in want_ids:
        # 取消自己的认领
        want_ids.remove(user.id)
    else:
        if want_ids:
            owner = db.query(User).get(want_ids[0])
            owner_name = owner.display_name if owner else "他人"
            raise HTTPException(status_code=400, detail=f"该创意已被「{owner_name}」认领")
        want_ids = [user.id]
    idea.want_ids = want_ids
    idea.updated_at = datetime.now()
    db.commit()
    db.refresh(idea)
    return _to_detail(idea, user, db)


@router.put("/{idea_id}/want", response_model=IdeaDetailOut)
def assign_want(
    idea_id: int,
    data: dict,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    """管理员指定「我想做」认领人（可传 null 取消指定）。"""
    require_permission(user, "ideas.want.assign", db)
    idea = db.query(Idea).get(idea_id)
    if not idea:
        raise HTTPException(status_code=404, detail="创意不存在")
    target_id = data.get("user_id")
    if target_id is None:
        idea.want_ids = []
    else:
        target = db.query(User).get(int(target_id))
        if not target:
            raise HTTPException(status_code=404, detail="指定的用户不存在")
        idea.want_ids = [target.id]
    idea.updated_at = datetime.now()
    db.commit()
    db.refresh(idea)
    return _to_detail(idea, user, db)


@router.get("/{idea_id}/comments", response_model=list[IdeaCommentOut])
def list_comments(
    idea_id: int,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    """评论列表：多人可在同一条创意下发表意见，按时间正序展示。"""
    idea = db.query(Idea).get(idea_id)
    if not idea:
        raise HTTPException(status_code=404, detail="创意不存在")
    rows = (
        db.query(IdeaComment)
        .filter(IdeaComment.idea_id == idea_id)
        .order_by(IdeaComment.id.asc())
        .all()
    )
    result = []
    for c in rows:
        result.append(
            IdeaCommentOut(
                id=c.id,
                idea_id=c.idea_id,
                user_id=c.user_id,
                user_name=(c.user.display_name if c.user else ""),
                content=c.content or "",
                created_at=c.created_at,
                is_owner=c.user_id == user.id,
            )
        )
    return result


@router.post("/{idea_id}/comments", response_model=IdeaCommentOut)
def create_comment(
    idea_id: int,
    data: IdeaCommentIn,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    """发表评论：仅做讨论，不改变创意状态，也不影响排期。"""
    require_permission(user, "ideas.comment", db)
    idea = db.query(Idea).get(idea_id)
    if not idea:
        raise HTTPException(status_code=404, detail="创意不存在")
    content = (data.content or "").strip()
    if not content:
        raise HTTPException(status_code=400, detail="评论内容不能为空")
    if len(content) > 500:
        raise HTTPException(status_code=400, detail="评论内容不能超过 500 字")
    comment = IdeaComment(
        idea_id=idea_id,
        user_id=user.id,
        content=content,
        created_at=datetime.now(),
    )
    db.add(comment)
    db.commit()
    db.refresh(comment)
    return IdeaCommentOut(
        id=comment.id,
        idea_id=comment.idea_id,
        user_id=comment.user_id,
        user_name=user.display_name,
        content=comment.content,
        created_at=comment.created_at,
        is_owner=True,
    )


@router.delete("/{idea_id}/comments/{comment_id}", response_model=dict)
def delete_comment(
    idea_id: int,
    comment_id: int,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    """删除评论：本人或超管可删。"""
    comment = db.query(IdeaComment).get(comment_id)
    if not comment or comment.idea_id != idea_id:
        raise HTTPException(status_code=404, detail="评论不存在")
    if comment.user_id != user.id and not user.role == "admin":
        raise HTTPException(status_code=403, detail="只能删除自己发表的评论")
    db.delete(comment)
    db.commit()
    return {"ok": True}


@router.put("/{idea_id}", response_model=IdeaDetailOut)
def update_idea(
    idea_id: int,
    data: IdeaIn,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    idea = db.query(Idea).get(idea_id)
    if not idea:
        raise HTTPException(status_code=404, detail="创意不存在")
    _apply_in(db, idea, data)
    db.commit()
    db.refresh(idea)
    return _to_detail(idea, user, db)


# 全流程状态：未使用 / 制作中 / 待发布 / 废弃 / 已完成（「已完成」展示为已发布）
# 「已排期」仅保留给历史数据兼容，新流程不再产生该状态：创作计划保存后立即生成制作记录并进入「制作中」。
# planned_at 语义为「发布日期」，只用于排期展示与更新提醒，不再控制制作何时开始，可提前做到「待发布」。
# 「备选库」为独立备选标记 is_backup，不是流程状态。
IDEA_STATUSES = ("未使用", "已排期", "制作中", "待发布", "废弃", "已完成")
# 兼容历史「未使用 / 已排期」互切接口（当前界面状态位已改为备选标记）
IDEA_STATUS_DIRECT = ("未使用", "已排期")


def _ensure_production(idea: Idea, user: User, db: Session):
    """进入「制作中」时幂等生成一条制作记录。

    开始时间以 idea.first_produced_at（初次制定计划的时间）为唯一来源：
    - 初次制定：记录当前时刻；
    - 修改计划、取消计划后重新制定：沿用初次值，绝不刷新。
    planned_at 是发布日期，与制作开始时间无关。
    """
    first_at = idea.first_produced_at
    if first_at is None:
        first_at = datetime.now()
        idea.first_produced_at = first_at
    existing = (
        db.query(Production)
        .filter(Production.idea_id == idea.id, Production.is_deleted.is_(False))
        .first()
    )
    if existing:
        # 已存在时只补空缺，不覆盖已有开始时间与进度
        if existing.produced_at is None:
            existing.produced_at = first_at
        if existing.publish_account_id is None and idea.publish_account_id is not None:
            existing.publish_account_id = idea.publish_account_id
        return existing
    production = Production(
        title=idea.title or "",
        cover=idea.cover or "",
        tags=list(idea.tags or []),
        douyin_url=idea.douyin_url or "",
        idea_id=idea.id,
        category_id=idea.category_id,
        publish_account_id=idea.publish_account_id,
        status="制作中",
        produced_at=first_at,
        created_at=datetime.now(),
        updated_at=datetime.now(),
        owner_id=idea.creator_id or user.id,
    )
    db.add(production)
    return production


@router.put("/{idea_id}/status", response_model=IdeaDetailOut)
def update_idea_status(
    idea_id: int,
    data: StatusUpdate,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    """兼容历史状态标签：仅在「未使用 / 已排期」之间互切。

    新流程由创作计划（/arrange）保存后立即生成制作记录并进入「制作中」，
    本接口不再承担推进制作流程的职责。
    """
    idea = db.query(Idea).get(idea_id)
    if not idea:
        raise HTTPException(status_code=404, detail="创意不存在")
    status = (data.status or "").strip()
    if status not in IDEA_STATUS_DIRECT:
        raise HTTPException(
            status_code=400,
            detail="该接口仅兼容历史「未使用 / 已排期」互切，制作请在创作计划中开始",
        )
    # 仅初始态可点状态标签切换；制作中及以后由创作计划/视频创作/发布数据控制
    if idea.status not in IDEA_STATUS_DIRECT:
        raise HTTPException(status_code=400, detail="当前状态不支持在灵感页切换，请到对应环节处理")
    idea.status = status
    idea.updated_at = datetime.now()

    db.commit()
    db.refresh(idea)
    return _to_detail(idea, user, db)


@router.put("/{idea_id}/arrange", response_model=IdeaDetailOut)
def arrange_idea(
    idea_id: int,
    data: IdeaArrangeIn,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    """创作计划弹窗：设置发布账号 / 创作人 / 发布日期，保存后立即开始制作。

    - 拥有「编辑创意」按钮权限即可操作，不限定归属人。
    - 字段缺省保持原值；显式传 null 清空对应字段。
    - 创作人为独立字段 creator_id（负责制作视频的人）。
    - publish_account_id 为「计划发布账号」，保存在创意上并同步到制作记录，供首页排期按账号归集。
    - planned_at 为「发布日期」，只用于排期展示与更新提醒，不再控制制作何时开始。
    - 保存后立即幂等生成制作记录并进入「制作中」，可提前做到「待发布」再等发布。
    """
    idea = db.query(Idea).get(idea_id)
    if not idea:
        raise HTTPException(status_code=404, detail="创意不存在")

    provided = data.model_fields_set
    # planned_at='cz' 表示加入创作库：只标记日期字段，不改状态、不生成制作记录
    is_library = "planned_at" in provided and data.planned_at == "cz"
    if "status" in provided and data.status is not None:
        status = (data.status or "").strip()
        if status not in IDEA_STATUSES:
            raise HTTPException(status_code=400, detail="无效状态，可选：" + " / ".join(IDEA_STATUSES))
        idea.status = status
    if "priority" in provided:
        priority = data.priority
        if priority is not None and priority not in (1, 2, 3):
            raise HTTPException(status_code=400, detail="无效优先级，可选：1 高 / 2 中 / 3 低")
        idea.priority = priority or 2
    if "planned_at" in provided:
        # 周计划里把某条计划改到别的发布日期时，原格子改为「非更新日」；
        # 新日期若曾被标记则解除。只改排期，不影响创意状态与制作记录。
        old_raw = idea.planned_at if idea.planned_at != "cz" else None
        new_raw = data.planned_at if data.planned_at != "cz" else None
        old_planned = old_raw.date().isoformat() if isinstance(old_raw, datetime) else None
        new_planned = new_raw.date().isoformat() if isinstance(new_raw, datetime) else None
        if old_planned and old_planned != new_planned:
            old_account_id = idea.publish_account_id
            new_account_id = (
                data.publish_account_id if "publish_account_id" in provided else old_account_id
            )
            if old_account_id:
                exists = (
                    db.query(AccountSkipDate)
                    .filter(
                        AccountSkipDate.account_id == old_account_id,
                        AccountSkipDate.skip_date == old_planned,
                    )
                    .first()
                )
                if not exists:
                    db.add(AccountSkipDate(account_id=old_account_id, skip_date=old_planned))
            if new_planned and new_account_id:
                db.query(AccountSkipDate).filter(
                    AccountSkipDate.account_id == new_account_id,
                    AccountSkipDate.skip_date == new_planned,
                ).delete(synchronize_session=False)
        idea.planned_at = data.planned_at
    if "publish_account_id" in provided:
        account_id = data.publish_account_id
        if account_id is not None:
            account = db.query(PublishAccount).get(int(account_id))
            if not account:
                raise HTTPException(status_code=404, detail="指定的发布账号不存在")
            account_id = account.id
        idea.publish_account_id = account_id
    if "creator_id" in provided:
        creator_id = data.creator_id
        if creator_id is None:
            idea.creator_id = None
        else:
            target = db.query(User).get(int(creator_id))
            if not target:
                raise HTTPException(status_code=404, detail="指定的创作人不存在")
            idea.creator_id = target.id

    # 保存创作计划即开始制作：立即生成制作记录，发布日期不作为开始门槛。
    # 若已有更靠后的制作进度，编辑计划不回退状态（创意状态是制作记录的投影）。
    existing = (
        db.query(Production)
        .filter(Production.idea_id == idea.id, Production.is_deleted.is_(False))
        .first()
    )
    if is_library:
        # 创作库是临时态：保留现有状态与制作记录，不回写账号/创作人
        production = existing
    else:
        if "status" not in provided or data.status is None:
            if existing and existing.status in ("待发布", "废弃", "已完成"):
                idea.status = existing.status
            else:
                idea.status = "制作中"
        production = existing
        if idea.status == "制作中":
            production = _ensure_production(idea, user, db)
        # 计划里的发布账号同步到制作记录，保证视频创作与首页排期使用同一账号
        if "publish_account_id" in provided and production is not None:
            production.publish_account_id = idea.publish_account_id
            production.updated_at = datetime.now()
        # 计划里改创作人时同步到已有制作记录，保证视频创作与创意灵感显示同一人
        if "creator_id" in provided and production is not None:
            production.owner_id = idea.creator_id
            production.updated_at = datetime.now()

    idea.updated_at = datetime.now()
    db.commit()
    db.refresh(idea)
    return _to_detail(idea, user, db)


@router.put("/{idea_id}/backup", response_model=IdeaDetailOut)
def toggle_backup(
    idea_id: int,
    data: dict = None,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    """切换备选标记：纯标记，不改变流程状态。拥有编辑权限即可操作。"""
    idea = db.query(Idea).get(idea_id)
    if not idea:
        raise HTTPException(status_code=404, detail="创意不存在")
    requested = None
    if isinstance(data, dict) and "is_backup" in data:
        requested = bool(data["is_backup"])
    idea.is_backup = (not bool(idea.is_backup)) if requested is None else requested
    idea.updated_at = datetime.now()
    db.commit()
    db.refresh(idea)
    return _to_detail(idea, user, db)


@router.get("/{idea_id}/cancel-plan-check")
def cancel_plan_check(
    idea_id: int,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    """取消排期前检查：视频创作记录是否填写了资产/平台/提示词等实际内容。

    仅统计用户主动填写的数据；标题/封面/标签/抖音链接为建记录时从创意复制的默认值，
    不算「已填写」，避免刚保存计划就被提示有数据。返回 has_data 与中文 fields 列表。
    """
    idea = db.query(Idea).get(idea_id)
    if not idea:
        raise HTTPException(status_code=404, detail="创意不存在")
    production = (
        db.query(Production)
        .filter(Production.idea_id == idea_id, Production.is_deleted.is_(False))
        .first()
    )
    if not production:
        return {"has_data": False, "fields": [], "message": ""}

    fields = []
    if (production.platform or "").strip():
        fields.append("创作平台")
    prompt_texts = [str((p.get("text") or "")) for p in (production.prompt or []) if isinstance(p, dict)]
    if any(t.strip() for t in prompt_texts):
        fields.append("提示词")
    asset_count = db.query(ProductionAsset).filter(ProductionAsset.production_id == production.id).count()
    if asset_count:
        fields.append("资产")
    char_count = db.query(ProductionCharacter).filter(ProductionCharacter.production_id == production.id).count()
    if char_count:
        fields.append("人物")
    if (production.video_file or "").strip():
        fields.append("成片")
    if (production.reference_url or "").strip():
        fields.append("参考视频")
    if (production.publish_platform or "").strip():
        fields.append("发布平台")
    if (production.publish_account_id):
        fields.append("发布账号")
    if (production.remark or "").strip():
        fields.append("备注")
    if production.duration is not None:
        fields.append("时长")

    has_data = bool(fields)
    message = (
        f"该创意的视频创作记录已填写「{'、'.join(fields)}」，取消计划会一并删除这条制作记录，创意回归「未使用」，且无法恢复，确定继续吗？"
        if has_data
        else ""
    )
    return {"has_data": has_data, "fields": fields, "message": message}


@router.post("/{idea_id}/cancel-plan", response_model=IdeaDetailOut)
def cancel_plan(
    idea_id: int,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    """创作计划弹窗确认取消排期：状态回退「未使用」，清空计划字段并移除制作记录。

    前端已在取消前调用 /cancel-plan-check：制作记录填写了资产/平台/提示词等数据时
    仅做二次确认，确认后一并清理制作记录及其关联数据；未填写则直接回退。
    保留 first_produced_at（初次制定计划的时间），重新制定计划时开始时间仍取初次值。
    """
    idea = db.query(Idea).get(idea_id)
    if not idea:
        raise HTTPException(status_code=404, detail="创意不存在")
    if idea.status not in ("已排期", "制作中", "待发布"):
        raise HTTPException(status_code=400, detail="仅「已排期 / 制作中 / 待发布」的创意可取消排期")
    # 已关联发布数据的记录不可删除，提前拦截避免「创意回未使用但制作记录仍在」的不一致
    bound = (
        db.query(Production)
        .filter(Production.idea_id == idea.id, Production.is_deleted.is_(False))
        .first()
    )
    if bound and (
        db.query(PublishStat).filter(PublishStat.production_id == bound.id).count() > 0
        or bool(bound.published_video_id)
    ):
        raise HTTPException(status_code=400, detail="该创作已关联发布数据，无法取消计划并删除制作记录")

    idea.status = "未使用"
    idea.creator_id = None
    idea.priority = 2
    idea.planned_at = None
    idea.publish_account_id = None
    idea.updated_at = datetime.now()
    production = (
        db.query(Production)
        .filter(Production.idea_id == idea.id, Production.is_deleted.is_(False))
        .first()
    )
    if production:
        # 已关联发布数据的记录不删除（状态不会到这里，仅作兜底保护）
        has_binding = (
            db.query(PublishStat).filter(PublishStat.production_id == production.id).count() > 0
            or bool(production.published_video_id)
        )
        if not has_binding:
            # 解除采集作品关联，避免留下指向已删制作记录的孤儿数据
            from ..models import DouyinImport
            db.query(DouyinImport).filter(DouyinImport.production_id == production.id).update(
                {DouyinImport.production_id: None}, synchronize_session=False
            )
            # assets / links 由 relationship 的 delete-orphan 级联清理
            db.delete(production)

    db.commit()
    db.refresh(idea)
    return _to_detail(idea, user, db)


@router.delete("/{idea_id}")
def delete_idea(
    idea_id: int,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    idea = db.query(Idea).get(idea_id)
    if not idea:
        raise HTTPException(status_code=404, detail="创意不存在")
    if idea.is_deleted:
        raise HTTPException(status_code=400, detail="该创意已隐藏，无需重复操作")
    # 创意灵感对所有用户放开编辑/删除，不校验按钮权限。
    # 但删除有硬前提：已进入视频创作/发布流程的记录不可删除。
    production = (
        db.query(Production)
        .filter(Production.idea_id == idea.id, Production.is_deleted.is_(False))
        .first()
    )
    if production:
        raise HTTPException(
            status_code=400,
            detail="该创意已进入视频创作流程，无法删除（请先到「视频创作」处理对应记录）",
        )
    if (idea.status or "") in ("制作中", "待发布", "已完成"):
        raise HTTPException(status_code=400, detail="该创意已进入制作或发布流程，无法删除")
    # 软删除：仅标记隐藏，保留记录与标签便于追溯
    idea.is_deleted = True
    idea.updated_at = datetime.now()
    db.commit()
    return {"ok": True}


@router.post("/{idea_id}/schedule", response_model=dict)
def schedule_idea(
    idea_id: int,
    data: ScheduleIn,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    """兼容旧排期接口：写入优先级/发布日期并立即进入「制作中」、生成制作记录。"""
    require_create(user)
    require_permission(user, "ideas.schedule", db)
    idea = db.query(Idea).get(idea_id)
    if not idea:
        raise HTTPException(status_code=404, detail="创意不存在")
    if idea.status not in ("未使用", "已排期"):
        raise HTTPException(status_code=400, detail="仅未使用 / 已排期的创意可设置排期")

    provided = data.model_fields_set
    if "priority" in provided:
        priority = data.priority
        if priority is not None and priority not in (1, 2, 3):
            raise HTTPException(status_code=400, detail="无效优先级，可选：1 高 / 2 中 / 3 低")
        idea.priority = priority or 2
    if "planned_at" in provided:
        idea.planned_at = data.planned_at
    if "category_id" in provided and data.category_id is not None:
        idea.category_id = data.category_id
    if "remark" in provided and data.remark:
        idea.remark = data.remark
    idea.status = "制作中"
    _ensure_production(idea, user, db)
    idea.updated_at = datetime.now()
    db.commit()
    db.refresh(idea)
    return {"id": idea.id, "title": idea.title or "", "idea_id": idea.id, "status": idea.status}
