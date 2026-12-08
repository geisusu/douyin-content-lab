# -*- coding: utf-8 -*-
"""抖音收藏/喜欢归档整理：解析 favorites.md / likes.md，规则分类 + 提要提炼，产出 catalog 与 summary。
提要只做原文摘录式提炼（取描述正文首句），不臆测、不补写。"""
import re, json, random, os
from collections import Counter, defaultdict
from pathlib import Path

BASE = Path(os.environ.get("DOUYIN_ARCHIVE_DIR", Path(__file__).resolve().parent.parent))
OUT = BASE / "organized"

# ============ 分类规则（优先级从高到低，命中即停，每条只进一个主类） ============
RULES = [
    ("新闻时事", ["时政", "新闻", "两会", "新规", "政策出台", "官方通报", "突发事件", "国际局势", "俄乌", "巴以", "台海", "外交部", "国务院", "社会热点", "时事", "外交"]),
    ("学习知识/考试", ["文职", "公考", "国考", "省考", "事业单位", "考研", "高考", "中考", "四级", "六级", "英语单词", "英语语法", "备考", "刷题", "真题", "知识点", "科普", "涨知识", "冷知识", "医学", "临床", "疾病", "解剖", "数学", "物理", "化学", "生物课", "历史", "地理", "哲学", "经济学", "社会学", "资本主义", "文明", "宇宙", "进化论", "读书", "书单", "名画", "神话", "考试", "学习", "讲解", "课堂", "老师讲", "世界史", "想象史", "英语", "口语", "跟读", "听力", "高数", "高等数学", "行测", "申论", "资料分析", "速算", "公务员", "书籍", "出版社", "上岸"]),
    ("科技AI/工具", ["AI", "人工智能", "大模型", "GPT", "ChatGPT", "Claude", "DeepSeek", "豆包", "开源", "GitHub", "编程", "代码", "Python", "软件", "智能体", "提示词", "API", "机器人", "芯片", "数码", "PPT", "Excel", "办公软件", "数据可视化", "无人机", "穿越机", "显卡", "装机", "电脑", "手机测评", "APP推荐", "效率工具", "自动化", "命令行"]),
    ("摄影影像", ["摄影", "相机", "镜头", "拍照", "构图", "调色", "修图", "剪辑", "转场", "航拍", "拍摄", "胶片", "富士", "佳能", "尼康", "索尼", "光影", "滤镜", "达芬奇", "蒙版", "废片", "人像", "vlog", "Vlog", "VLOG", "延时摄影", "星空摄影", "出片", "汉服", "胶卷", "扫街"]),
    ("游戏", ["游戏", "电竞", "王者荣耀", "原神", "英雄联盟", "无畏契约", "我的世界", "Minecraft", "Steam", "手游", "端游", "和平精英", "吃鸡", "崩坏", "绝区零", "明日方舟", "艾尔登法环", "黑神话", "CS2", "LOL", "GTA", "赛博朋克2077", "边缘行者", "光遇", "瓦罗兰特", "csgo", "荒野大镖客", "sky光遇"]),
    ("影视/动漫二次元", ["电影", "电视剧", "动漫", "番剧", "二次元", "影视", "影评", "漫剪", "国漫", "日漫", "奥特曼", "火影", "海贼王", "柯南", "追剧", "剧场版", "配音", "动画"]),
    ("音乐", ["音乐", "歌曲", "翻唱", "歌手", "吉他", "钢琴", "架子鼓", "说唱", "演唱会", "专辑", "唱歌", "弹唱", "DJ", "作曲", "编曲", "乐队", "民谣", "摇滚"]),
    ("美食", ["美食", "做饭", "菜谱", "烹饪", "吃播", "探店", "小吃", "火锅", "烧烤", "奶茶", "烘焙", "下厨", "食谱", "好吃", "咖啡", "甜品", "夜宵"]),
    ("旅行/风景", ["旅行", "旅游", "自驾", "露营", "景点", "风景", "大自然", "日落", "星空", "海边", "徒步", "爬山", "雪山", "草原", "海岛", "古镇", "打卡地", "穷游"]),
    ("健身运动", ["健身", "减肥", "增肌", "篮球", "足球", "跑步", "马拉松", "游泳", "瑜伽", "训练", "羽毛球", "乒乓球", "滑雪", "骑行", "撸铁", "体测", "运动", "NBA", "世界杯", "奥运"]),
    ("搞笑娱乐", ["搞笑", "沙雕", "鬼畜", "meme", "MEME", "整活", "段子", "笑死", "综艺", "脱口秀", "小品", "相声", "八卦", "抽象", "迷惑行为"]),
    ("情感人生/文案", ["情感", "人生", "文案", "治愈", "语录", "扎心", "爱情", "恋爱", "分手", "婚姻", "自律", "成长", "孤独", "青春", "回忆", "人性", "处世", "心理", "故事", "人间", "感悟", "释怀", "老去", "mbti", "INFP", "ENFP", "人格", "情商", "家庭教育", "亲子"]),
]
CAT_ORDER = [c for c, _ in RULES] + ["其他"]

def classify(text):
    for cat, kws in RULES:
        for kw in kws:
            if kw.lower() in text.lower():
                return cat, kw
    return "其他", ""

# ============ 解析清单 ============
def parse_md(path, kind):
    entries = []
    blocks = re.split(r"\n### ", path.read_text(encoding="utf-8"))
    for b in blocks[1:]:
        lines = b.split("\n")
        m = re.match(r"(\d+)\.\s*(.*)", lines[0].strip())
        if not m:
            continue
        e = {"idx": int(m.group(1)), "title": m.group(2).strip(), "kind": kind}
        for ln in lines[1:]:
            ln = ln.strip()
            for key in ["作者", "ItemId", "发布时间", "点赞时间", "收藏时间", "描述", "链接", "备注", "信息来源"]:
                if ln.startswith(f"- {key}："):
                    e[key] = ln[len(key) + 3:].strip()
        entries.append(e)
    return entries

def is_deleted(e):
    if "不存在" in e.get("备注", ""):
        return True
    return e["title"] in ("（无标题信息）",) and "作者" not in e

def clean_text(s):
    return re.sub(r"\s+", " ", s or "").strip()

def make_summary(e):
    """一句话提要：只摘录/轻整原文，不补写。返回 (提要, 依据标记)"""
    title = clean_text(e["title"])
    desc = clean_text(e.get("描述", ""))
    # 去掉描述中的 hashtag，得到正文
    body = re.sub(r"#[^#\s]+", "", desc).strip(" #")
    body = clean_text(body)
    title_no_tag = clean_text(re.sub(r"#[^#\s]+", "", title).strip(" #"))
    if body and body != title_no_tag and len(body) >= 8:
        # 取正文前两句内、截断到 90 字
        parts = re.split(r"(?<=[。！？])", body)
        s = parts[0]
        if len(s) < 25 and len(parts) > 1:
            s += parts[1]
        if len(s) > 90:
            s = s[:90].rstrip("，、；") + "…"
        return s, "据描述"
    if title_no_tag and title not in ("（无标题）", "（无标题信息）"):
        return title_no_tag, "仅凭标题"
    if body:
        return body[:90], "仅凭标题"
    # 有作者/链接但无任何文字：按链接类型说明形态
    link = e.get("链接", "")
    form = "图文" if ("/note/" in link or "/slides/" in link) else "视频"
    return f"{form}作品，原始数据无文字标题/描述", "无文字信息"

def trim_link(link):
    return link.split("?")[0] if link else ""

def process(kind, filename):
    entries = parse_md(BASE / filename, kind)
    alive, deleted = [], []
    for e in entries:
        if is_deleted(e):
            deleted.append(e)
            continue
        text = f"{e['title']} {e.get('描述','')} {e.get('作者','')}"
        cat, kw = classify(text)
        summ, basis = make_summary(e)
        e.update({"cat": cat, "kw": kw, "summary": summ, "basis": basis})
        alive.append(e)
    return alive, deleted

def write_catalog(kind_label, alive, deleted, outname):
    by_cat = defaultdict(list)
    for e in alive:
        by_cat[e["cat"]].append(e)
    lines = [f"# 抖音{kind_label}整理目录（饮茶先啊）", "",
             f"共 {len(alive) + len(deleted)} 条：有内容 {len(alive)} 条，已不存在 {len(deleted)} 条。",
             "提要为原文摘录式提炼：标「据描述」者出自视频描述正文；标「仅凭标题」者原始数据只有标题、无更多文字说明。", ""]
    for cat in sorted(by_cat, key=lambda c: -len(by_cat[c])):
        lines.append(f"## {cat}（{len(by_cat[cat])} 条）")
        lines.append("")
        for e in by_cat[cat]:
            t = e.get("发布时间", "")
            timebit = f"发布 {t}" if t else ""
            if kind_label == "喜欢" and e.get("点赞时间"):
                timebit = (timebit + "｜" if timebit else "") + f"点赞 {e['点赞时间']}"
            if kind_label == "收藏":
                timebit = (timebit + "｜" if timebit else "") + "收藏时间 未提供"
            link = trim_link(e.get("链接", ""))
            linkbit = f"｜[链接]({link})" if link else ""
            author = e.get("作者", "（未提供）")
            lines.append(f"- **{e['summary']}**（{e['basis']}） — 作者：{author}｜{timebit}｜ItemId：{e['ItemId']}{linkbit}")
        lines.append("")
    lines.append(f"## 已不存在（{len(deleted)} 条）")
    lines.append("")
    lines.append("以下作品已删除/不存在，原始数据只有 ItemId，无内容可整理：")
    lines.append("")
    for e in deleted:
        lines.append(f"- ItemId：{e['ItemId']}")
    (OUT / outname).write_text("\n".join(lines), encoding="utf-8")
    return by_cat

def main():
    fav_alive, fav_del = process("收藏", "favorites.md")
    like_alive, like_del = process("喜欢", "likes.md")
    fav_cats = write_catalog("收藏", fav_alive, fav_del, "catalog_favorites.md")
    like_cats = write_catalog("喜欢", like_alive, like_del, "catalog_likes.md")

    # ---- 统计 ----
    total = len(fav_alive) + len(fav_del) + len(like_alive) + len(like_del)
    ndel = len(fav_del) + len(like_del)
    authors = Counter()
    tags = Counter()
    kw_hits = Counter()
    for e in fav_alive + like_alive:
        if e.get("作者"):
            authors[e["作者"]] += 1
        for t in re.findall(r"#([^#\s]+)", e.get("描述", "") + " " + e["title"]):
            tags[t] += 1
        if e["kw"]:
            kw_hits[e["kw"]] += 1
    fav_cnt = Counter(e["cat"] for e in fav_alive)
    like_cnt = Counter(e["cat"] for e in like_alive)

    s = ["# 抖音收藏/喜欢整理总览", "",
         f"- 总条数：{total}（收藏 {len(fav_alive)+len(fav_del)}，喜欢 {len(like_alive)+len(like_del)}）",
         f"- 已不存在：{ndel} 条，占 {ndel/total*100:.1f}%（收藏 {len(fav_del)}，喜欢 {len(like_del)}）",
         f"- 有内容可整理：{total-ndel} 条", "",
         "## 分类分布（有内容条目）", "",
         "| 分类 | 收藏 | 收藏占比 | 喜欢 | 喜欢占比 | 合计 |",
         "|---|---|---|---|---|---|"]
    allcats = sorted(set(list(fav_cnt) + list(like_cnt)), key=lambda c: -(fav_cnt[c] + like_cnt[c]))
    for c in allcats:
        f, l = fav_cnt[c], like_cnt[c]
        s.append(f"| {c} | {f} | {f/len(fav_alive)*100:.1f}% | {l} | {l/len(like_alive)*100:.1f}% | {f+l} |")
    s += ["", "## 收藏 vs 喜欢的兴趣差异（占比差，收藏−喜欢）", ""]
    diffs = sorted(allcats, key=lambda c: -(fav_cnt[c]/len(fav_alive) - like_cnt[c]/len(like_alive)))
    for c in diffs:
        d = fav_cnt[c]/len(fav_alive)*100 - like_cnt[c]/len(like_alive)*100
        s.append(f"- {c}：{d:+.1f} 个百分点")
    s += ["", "## 高频作者 Top 20（收藏+喜欢合并）", ""]
    for a, n in authors.most_common(20):
        s.append(f"- {a}：{n} 条")
    s += ["", "## 高频 hashtag Top 30", ""]
    for t, n in tags.most_common(30):
        s.append(f"- #{t}：{n} 次")
    s += ["", "## 分类命中关键词 Top 20（主题词参考）", ""]
    for k, n in kw_hits.most_common(20):
        s.append(f"- {k}：{n} 次")
    (OUT / "summary.md").write_text("\n".join(s), encoding="utf-8")

    # ---- 规则留档 ----
    r = ["# 分类规则表（organize.py 使用）", "",
         "优先级从高到低，扫描「标题+描述+作者」全文，命中即停，每条只进一个主类；全部未命中进「其他」。", ""]
    for cat, kws in RULES:
        r.append(f"- **{cat}**：{'、'.join(kws)}")
    r.append("- **其他**：以上均未命中")
    (OUT / "classify_rules.md").write_text("\n".join(r), encoding="utf-8")

    # ---- 抽查样本 ----
    random.seed(42)
    sample = random.sample(fav_alive, 15) + random.sample(like_alive, 15)
    chk = []
    for e in sample:
        chk.append(f"[{e['kind']}#{e['idx']}] 分类={e['cat']}(命中:{e['kw'] or '无'}) 提要={e['summary']}({e['basis']})\n  原标题：{e['title']}\n  原描述：{clean_text(e.get('描述',''))[:150]}\n  作者：{e.get('作者','')}")
    (OUT / "spotcheck_sample.txt").write_text("\n\n".join(chk), encoding="utf-8")

    print(json.dumps({
        "fav_alive": len(fav_alive), "fav_del": len(fav_del),
        "like_alive": len(like_alive), "like_del": len(like_del),
        "fav_cats": dict(fav_cnt), "like_cats": dict(like_cnt),
        "title_only": sum(1 for e in fav_alive + like_alive if e["basis"] == "仅凭标题"),
    }, ensure_ascii=False, indent=1))

if __name__ == "__main__":
    main()
