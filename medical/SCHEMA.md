# 事实点 Schema v2（设计定版，v1 数据兼容）

v1 `fact_points.jsonl` 字段：video_id / cat / title / fact_no / fact / type / verdict / evidence / attribution / suggestion。

v2 新增字段（新样本起强制，旧数据不回填伪造）：
- `source_span{start,end,quote}`：提炼必须锚定原文偏移，脚本断言 `text[start:end]==quote`，对不上打回。
- `qualifiers{modality,quantifier,polarity,condition,population,temporal,attribution}` + `qualifier_diff`：限定词逐项比对原文与提炼。
- `entities[]`：药名/疾病/检查实体，提炼实体必须在原文实体表内。
- `evidence_refs[{evidence_id,source,span,quote,version}]`：判定只能引用已落库 evidence_id，无证据标 `not_verifiable`，禁止模型自创出处。
- `labels{primary_error,secondary_errors[]}`：主因单选、次因多选，终结 A/B 多选语义混乱。
- `review{reviewer,blind,adjudicator}`：提炼与判定分离、盲法乱序；同模型自评标「未独立复核」。

规则校验只 flag 不改判（见 scripts/qc_metrics.py）：全称词、危险安抚词、强动词、数字出现均转人工复核。
指标门槛（回归门槛，非统计保证）：限定词保留率≥95%、危险遗漏率≤5% 且危险项 100% 人审、药名实体变形 0、引用可核验率 100%。
