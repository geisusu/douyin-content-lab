# 医学检索最小版（设计，未执行）

按声明类型选源：剂量/禁忌→现行药品说明书；诊疗推荐→现行指南/共识；机制→教材/综述；新证据→PubMed 系统综述。
查询：从原子声明抽 subject+predicate+object+qualifiers，生成 2-3 条（精确实体+关系、中英同义词、指南/说明书标题+年份），top-k=5。
防引用幻觉：检索结果先落 evidence_store 生成 evidence_id，判定只能引用已有 ID 并带 quote；无证据标 not_verifiable 单独统计。
指标：Recall@5、证据支持率、判定-人判一致率、引用幻觉率（目标 0）。
不做 GraphRAG：128 点瓶颈在标准与证据链，不在图检索。
