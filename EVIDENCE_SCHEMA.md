# 统一证据与真实性模型
`scholar_evidence`每行：evidence_id（E+内容摘要）、paper_id、page_number（PDF物理页，1起）、source_text、evidence_type、figure_or_table_id、extraction_method、content_hash、document_hash、location_status、created。
类型包括text、figure相关证据、visual_interpretation等；以实际返回modality为准。证据ID绑定文档版本/页码/内容/图号；删除或重建后重新检查有效性。

论断分离存储：scholar_claims(claim_id,message_id,claim_text,claim_kind,created)；scholar_claim_links(claim_id,evidence_id,support_status,reviewer,reason,checks)。一条论断可有多证据，一条证据可支持多论断。不是将claim_id强行嵌入不可复用证据行。

来源定位状态：located / unverified / stale。located仅表示原始文档/页码/片段可定位，绝不代表研究结论真实。文本必须匹配原切块；图表检查原始文档与活动图表版本。
语义状态：支持、部分支持、冲突、证据不足、无法判断。默认无法判断；程序仅标记数值未找到、因果措辞等风险，不自动证明蕴含。
模型核验返回结构化JSON并映射预期ID；无效/缺失项保留无法判断。scholar_assessments保留模型原始结果，reviewer区分模型与人工；人工标注不被模型覆盖。

图表记录包含F开头id、paper_id、page、label、kind、caption、related_text、bbox、method、status、revision、active。bbox是PDF坐标候选区域，需核对。人工裁剪产生新版本，退休旧ID，旧引用可识别失效。
视觉观察按owner_id隔离；其自然语言输出并非原图中数值的自动真值。矩阵存字段JSON、证据ID、revision和status，修改使用乐观锁。

查看路径：科研Agent回答 → 来源/论断展开 → 原文与页码 → PDF页/图表裁剪。引用验证接口在/research/scholar/evidence/{id}；必须拥有会话和知识库访问权限。
