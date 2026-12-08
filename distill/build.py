#!/usr/bin/env python3
import json, os, re
from datetime import datetime, timezone, timedelta
from collections import Counter

TZ = timezone(timedelta(hours=8))
BASE = os.environ.get("DOUYIN_ARCHIVE_DIR", os.path.dirname(os.path.abspath(__file__)))
RAW = os.path.join(BASE, "raw")

enrich = {}
ef = os.path.join(RAW, "video_get_batches.json")
if os.path.exists(ef):
    enrich = json.load(open(ef))

def fmt_ts(sec=None, ms=None, us=None):
    if ms is not None:
        t = ms / 1000
    elif us is not None:
        t = us / 1_000_000
    elif sec is not None:
        t = sec
    else:
        return ""
    try:
        return datetime.fromtimestamp(t, TZ).strftime("%Y-%m-%d %H:%M")
    except Exception:
        return ""

def parse_item(obj):
    """obj: {'ItemInfo':..., 'RelatedUserInfo':...} -> dict"""
    ii = obj.get("ItemInfo", {}) or {}
    bi = ii.get("BaseInfo", {}) or {}
    author = ""
    oid = bi.get("OpenUserId")
    for k, v in (obj.get("RelatedUserInfo") or {}).items():
        b = (v or {}).get("BaseInfo", {}) or {}
        if b.get("OpenId") == oid:
            author = b.get("Nickname", "") or ""
            break
    if not author and obj.get("RelatedUserInfo"):
        # fall back: first entry whose key starts with the item id
        iid = str(bi.get("Id"))
        for k, v in obj["RelatedUserInfo"].items():
            if k.startswith(iid + "."):
                author = ((v or {}).get("BaseInfo", {}) or {}).get("Nickname", "") or ""
                break
    return {
        "id": str(bi.get("Id")),
        "title": (bi.get("ItemTitle") or "").strip(),
        "desc": (bi.get("Desc") or bi.get("Caption") or "").strip(),
        "author": author,
        "create_time": bi.get("CreateTime"),
        "share_url": ((ii.get("ShareInfo") or {}).get("Url") or ""),
    }

def load_kind(kind):
    pages = json.load(open(os.path.join(RAW, f"{kind}_pages.json")))
    order, items, timemap, filters = [], {}, {}, {}
    for p in pages:
        d = p["data"]["data"]
        for x in (d.get("ItemIds") or []):
            sid = str(x)
            if sid not in items and sid not in order:
                order.append(sid)
            items.setdefault(sid, None)
        for it in (d.get("Items") or d.get("AwemeList") or []):
            parsed = parse_item(it)
            if parsed["id"] and items.get(parsed["id"]) is None:
                items[parsed["id"]] = parsed
                items[parsed["id"]]["source"] = "列表自带"
        for k, v in (d.get("ItemTimeMap") or {}).items():
            timemap[str(k)] = v
        for k, v in (d.get("FilterReason") or {}).items():
            filters[str(k)] = v
    # enrich missing
    for sid in order:
        if items.get(sid) is None and sid in enrich and isinstance(enrich[sid], dict) and "ItemInfo" in enrich[sid]:
            parsed = parse_item(enrich[sid])
            parsed["source"] = "video get 补查"
            items[sid] = parsed
    return order, items, timemap, filters

CATS = [
    ("AI/科技", ["ai", "人工智能", "大模型", "gpt", "deepseek", "claude", "开源", "github", "代码", "编程", "软件", "电脑", "芯片", "机器人", "智能体", "agent", "提示词", "显卡", "模型", "自动化", "黑科技", "科技"]),
    ("学习/知识", ["医学", "临床", "考试", "英语", "四级", "学习", "知识", "历史", "哲学", "文学", "阅读", "考研", "公考", "文职", "细胞", "疾病", "患者", "医生", "教程", "科普", "为什么", "原理"]),
    ("摄影", ["摄影", "相机", "镜头", "拍照", "尼康", "佳能", "索尼", "光圈", "星空", "银河", "延时摄影", "构图", "修图", "胶片", "富士"]),
    ("游戏/电竞", ["游戏", "王者荣耀", "原神", "电竞", "steam", "我的世界", "minecraft", "apex", "英雄联盟", "cs2", "瓦罗兰特", "无畏契约"]),
    ("宠物", ["猫", "狗", "宠物", "喵", "小猫", "小狗", "猫咪", "狗狗", "金毛", "布偶"]),
    ("美食", ["美食", "好吃", "做饭", "菜谱", "火锅", "烧烤", "蛋糕", "奶茶", "吃播", "小吃", "下厨", "食谱"]),
    ("旅行", ["旅行", "旅游", "自驾", "露营", "景点", "风景", "爬山", "海边", "大海", "日落", "云海"]),
    ("情感/人生", ["爱情", "喜欢", "情绪", "抑郁", "焦虑", "心理", "人生", "成长", "孤独", "治愈", "遗憾", "青春"]),
    ("生活", ["生活", "日常", "家居", "收纳", "穿搭", "健身", "减肥", "省钱", "购物", "工作", "职场", "自律", "早起", "宿舍"]),
    ("娱乐", ["搞笑", "电影", "音乐", "舞蹈", "明星", "综艺", "动漫", "二次元", "meme", "直播", "唱歌", "翻唱", "鬼畜"]),
]

def classify(text):
    t = text.lower()
    best, bestn = "其他", 0
    for name, kws in CATS:
        n = sum(1 for k in kws if k.lower() in t)
        if n > bestn:
            best, bestn = name, n
    return best

def build_md(kind, label, action_label):
    order, items, timemap, filters = load_kind(kind)
    lines = [f"# 抖音{label}清单（饮茶先啊）", "",
             f"共 {len(order)} 条（按拉取顺序，最新在前）。数据来源：douyin-open-cli 全量分页拉取 + video get 批量补查。", ""]
    noinfo = 0
    cat_counter = Counter()
    for idx, sid in enumerate(order, 1):
        it = items.get(sid)
        if it is None:
            noinfo += 1
            cat_counter["其他"] += 1
            title = "（无标题信息）"
            lines.append(f"### {idx}. {title}")
            lines.append(f"- 作者：（原始数据未提供）")
            lines.append(f"- ItemId：{sid}")
            if kind == "likes" and sid in timemap:
                lines.append(f"- 点赞时间：{fmt_ts(ms=timemap[sid])}")
            elif kind == "favorites":
                lines.append(f"- 收藏时间：（原始数据未提供单条收藏时间）")
            note = "作品已不存在（video get 返回 NotExistVideos）" if (enrich.get(sid) or {}).get("not_exist") else "列表与补查均未返回详情"
            lines.append(f"- 备注：{note}" + (f"；过滤原因：{filters[sid]}" if sid in filters else ""))
            lines.append("")
            continue
        title = it["title"] or (it["desc"].split("\n")[0][:60] if it["desc"] else "（无标题）")
        cat_counter[classify((it["title"] + " " + it["desc"]))] += 1
        lines.append(f"### {idx}. {title}")
        lines.append(f"- 作者：{it['author'] or '（原始数据未提供）'}")
        lines.append(f"- ItemId：{sid}")
        if it["create_time"]:
            lines.append(f"- 发布时间：{fmt_ts(sec=it['create_time'])}")
        if kind == "likes":
            lines.append(f"- 点赞时间：{fmt_ts(ms=timemap[sid]) if sid in timemap else '（原始数据未提供）'}")
        else:
            lines.append(f"- 收藏时间：（原始数据未提供单条收藏时间）")
        desc = re.sub(r"\s+", " ", it["desc"]).strip()
        if desc:
            lines.append(f"- 描述：{desc}")
        if it["share_url"]:
            lines.append(f"- 链接：{it['share_url']}")
        extra = f"信息来源：{it.get('source','')}"
        if sid in filters:
            extra += f"；过滤原因：{filters[sid]}"
        lines.append(f"- {extra}")
        lines.append("")
    path = os.path.join(BASE, f"{kind}.md")
    open(path, "w").write("\n".join(lines))
    return {"kind": kind, "total": len(order), "noinfo": noinfo, "cats": cat_counter, "path": path}

stats = {}
for kind, label in [("favorites", "收藏"), ("likes", "喜欢")]:
    stats[kind] = build_md(kind, label, "")
    print(kind, stats[kind]["total"], "noinfo:", stats[kind]["noinfo"], dict(stats[kind]["cats"]))

status = json.load(open(os.path.join(RAW, "pull_status.json")))
now = datetime.now(TZ).strftime("%Y-%m-%d %H:%M")
lines = ["# 抖音收藏 / 喜欢全量归档总览", "",
         f"- 账号：饮茶先啊",
         f"- 拉取完成时间：{now}（Asia/Shanghai）",
         f"- 拉取方式：douyin-open-cli 串行分页（每页 30 条，Cursor 分页），缺详情条目用 video get 批量补查（每批 20 个 ID）", ""]
for kind, label in [("favorites", "收藏"), ("likes", "喜欢")]:
    s = stats[kind]
    st = next(x for x in status if x["kind"] == kind)
    lines.append(f"## {label}")
    lines.append(f"- 总数（去重后）：{s['total']} 条，共 {st['pages']} 页")
    lines.append(f"- 是否完整拉完：{'是，最后一页 HasMore=False' if st['complete'] else '否，断点 Cursor=' + str(st['break_cursor'])}")
    lines.append(f"- 未补全信息（只有 ItemId、无标题/作者）：{s['noinfo']} 条")
    lines.append(f"- 主题分布（按标题/描述关键词粗分）：")
    for cat, n in s["cats"].most_common():
        lines.append(f"  - {cat}：{n}")
    lines.append("")
lines.append("## 说明")
lines.append("- 收藏接口不提供单条收藏时间，收藏清单中该字段统一标注未提供；喜欢清单有点赞时间（ItemTimeMap）。")
lines.append("- 列表接口本身只返回约一半条目的详情，其余仅有 ItemId（部分带过滤原因，如 status_self_see / status_deleted）；已用 video get 批量补查全部缺详情条目，补查后仍无信息的条目多为作品已删除/不存在。")
lines.append("- 原始分页 JSON 在 raw/ 目录：favorites_pages.json、likes_pages.json、video_get_batches.json。")
open(os.path.join(BASE, "index.md"), "w").write("\n".join(lines))
print("index written")
