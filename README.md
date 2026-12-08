# douyin-content-lab · 抖音内容分析与蒸馏

一条完整的个人抖音内容处理链：**取原声 → AI 真听 + 声学测量互证 → 口播优先分流 → 精髓提炼与风格蒸馏**。把收藏/喜欢的 2,172 条视频从「吃灰的收藏夹」变成可检索、可复习的文本知识。

```
分享链接 ─► analyzer/  取原声 + Gemini 真听 + librosa 客观测量 ─► report.md
收藏名单 ─► distill/   官方CLI拉名单 → 规则分类 → 取口播定级
                        ├ 口播主导 → 精髓提炼（prompts/essence_prompt.md）
                        ├ 靠画面   → 抽帧队列
                        └ 高价值作者 → 风格蒸馏（prompts/style_distill_prompt.md）
```

## analyzer/ · 音频一键分析

给一个抖音分享链接，短视频约 21 秒产出分析报告：大模型主观听感与 librosa 客观测量（时长/响度/起音密度/间隔不均匀度）并排互证。

```bash
cd analyzer && pip install -r requirements.txt   # 需要 ffmpeg
export GEMINI_API_KEY=<你的 Google AI Studio key>
bash dy.sh "https://v.douyin.com/xxxxxx/"
```

关键设计（踩过的坑）：
- 取音频不走 yt-dlp/f2/网页接口（都要 cookie 或签名，实测全被拦），走手机端 feed 接口取原声直链，无原声才抽音轨。
- 听感必须带文案上下文锚定：不给锚定时模型曾把钢琴误听成 8-bit；给锚定并声明「判断以实际听到的为准」后准确。
- Gemini 听与本地测量并行：短视频单条约 21 秒（实测）；1,884 条批量实测处理耗时中位 24 秒、约为音频时长的 1/5。

## distill/ · 收藏蒸馏流水线

方法全文见 [distill/METHOD.md](distill/METHOD.md)。核心是**口播优先分流**：先拿口播文本定级，口播能承载内容的直接提炼，不为画面内容提前付下载和抽帧的成本；不开放下载的降档标注「未看本体」，不假装看过。

批跑工程：逐条落盘、断点续跑、429 额度墙自动停派并收尾下次续；进度锁必须用可重入锁（普通 Lock 曾实测自死锁）。

## prompts/ · 提示词模板（两部分共用）

| 模板 | 用途 |
|---|---|
| `classify_prompt.txt` | 四分类：口播主导/音乐主导/口播音乐相当/其他，含判定口径 |
| `essence_prompt.md` | 精髓提炼：一句话精髓+论据链+原文金句 |
| `style_distill_prompt.md` | 作者风格蒸馏：特征必须给原文例句支撑，给不出就删 |

## 隐私边界

本仓只有代码、方法与提示词模板。原始名单、音频、转写全文、蒸馏档案都是私人材料，永不进仓；`.gitignore` 默认排除全部数据与产出目录。姊妹仓：[shiji](https://github.com/geisusu/shiji) 蒸馏聊天记录（人），本仓蒸馏作品内容。

## License

MIT
