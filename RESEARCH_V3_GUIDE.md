<!-- SCHOLAR-DELIVERY -->
> 2026-11-05：当前已升级至 ScholarRAG-Agent 0.4.0。请先阅读 [使用指南](USER_GUIDE.md)、[功能验收矩阵](FEATURE_MATRIX.md)、[测试报告](TEST_REPORT.md) 与 [评测报告](EVALUATION_REPORT.md)。以下历史说明保留供参考。

# 交互、综述与视觉问答升级（2026-11-05）

修改前代码快照：`logs/before-research-v3-*`。保留知识库、索引、权限及历史，未推送Git或安装系统软件。

## 新版工作区

| 左侧入口 | 操作 |
|---|---|
| 阅读与问答 | 确认论文范围→选择问答/方法/对照任务→底部固定输入框提问 |
| 综述写作 | 选择1–8篇论文→输入主题、读者、篇幅和结构要求 |
| 图表解读 | 选论文与PDF物理页码→本地预览→明确授权发送所选整页 |
| 文档库 | 上传、进度、版本、下载、回收站；此页不显示聊天输入 |
| 历史会话 | 恢复后自动打开原任务与原范围 |
| 成员与审计 | 账号、知识库授权及操作记录 |

页面显示当前知识库、任务和文档数量，范围不符合要求时解释原因。改变范围/任务会开启新会话；旧记录仍在历史中。检索记录默认折叠；正文与引用可下载Markdown，完整证据可导出JSON。模型配置移到侧栏折叠区。

## 综述流程

普通问答仍使用混合Top10。综述按“每篇文献 × 目的发现/设计样本/验证局限”分别检索，每路采用本地Chroma语义与FTS5/BM25的RRF融合，再轮询去重，每篇最多8片段，最多8篇。以证据矩阵组织主题综合，避免全局TopK只覆盖少数论文。

输出包含标题、摘要、材料范围、逐篇矩阵、主题进展、一致与分歧、研究空白、设计建议、结论及文件名引用映射。DeepSeek使用6144输出Token预算和120秒模型超时，客户端等待上限300秒。未引用的论文会在取证记录中警告。

这是基于用户所提供文献的“叙述性综述草稿”，未检索外部数据库或完整筛查全文，不是系统综述、PRISMA筛查或Meta分析。引用标号有效不保证每个事实被引文支持，需要人工复核。

## 多模态第一阶段

文本检索继续使用MiniLM/Chroma/FTS5。视觉分支只在用户确认后，将指定PDF页本地渲染为PNG，最长边不超过2000像素、8MB，通过阿里云百炼发送到Qwen-VL。图像引用[V1]，文字引用[S1]等；历史/导出保留模态、文档和物理页码。

实际Key仅保存在被Git忽略的`.env`。模板：

```dotenv
DASHSCOPE_API_KEY=
DASHSCOPE_BASE_URL=https://dashscope.aliyuncs.com/compatible-mode/v1
QWEN_VL_MODEL=qwen3-vl-plus
QWEN_USE_ENV_PROXY=false
```

Key地域与接口须匹配，也支持百炼官方业务空间域名。后端拒绝非官方接口地址；调用失败只审计错误类别，不记录请求图像或密钥。模型可能误读小字、图例、坐标或统计量，需核对原图。

### 502网络故障修复（2026-11-05）

用户页码解读两次失败，审计均为`APIConnectionError`，不是PDF解析或明确的Key/权限拒绝。当前环境存在全局代理，曾观察到代理TLS连接中断；本次连通探测直连和代理都返回200，故不能断言每次故障均由代理导致。
Qwen视觉分支现默认独立直连HTTPS（`QWEN_USE_ENV_PROXY=false`），保留TLS校验，不改变系统代理；确需环境代理时设为true。只对TCP/TLS建立失败安全重试一次，不重发不确定的读取失败。UI分别说明连接、认证、权限与限流错误。
真实合成柱状图复测通过：`logs/research-vision-network-retest.log`。连接重试/读取不重试的专项检查通过。未重新发送用户论文页面。

**明确边界**：这是指定页面视觉问答，不是全库图像向量召回。尚无自动图表检测/裁切、图注关联索引、视觉Embedding、跨图搜索、视觉证据自动参与综述或扫描件OCR。当前上传仍须文本入库成功。不能把图注文本或页面预览说成已实现完整多模态RAG。

## 面试表述与后续评测

可准确介绍为：文本混合检索保证术语与语义匹配；按需视觉分支读取图表像素，以单页授权控制数据流与成本；综述通过逐文档、多维取证减少覆盖偏置。

后续对比纯文本、图注增强、整页视觉、图表裁切视觉四组基线，分别评测Recall@K、图表数值识别、引用正确率、综述文献覆盖与成本，再决定是否增加图文双索引和跨模态重排。尚未完成的能力不能写为已完成贡献。

## 实际测试证据

- `logs/research-v3-acceptance.json`/`.log`：合成PDF隔离入库、权限、范围、版本、删除恢复、引用、综述及视觉防护；真实DeepSeek综述引用两篇合成论文，正确覆盖86/240样本。视觉防护部分明确为Mock。
- `logs/research-v3-frontend.log`：登录、六个工作区、单篇/对照限制、综述输入、文档库无聊天框、视觉页码与授权、历史导航通过。
- `scripts/check_research_vision_real.py`：独立目录生成A/B/C=20/40/60的合成柱状图并调用真实Qwen-VL。真实结果见`logs/research-v3-vision-real.json`与`.log`；不能用Key已配置或Mock通过替代真实识图成功。
- 全部自动模型测试仅使用合成材料，未发送用户论文。

本次真实视觉最终结果为 **PASS**：Qwen-VL读取出A=20、B=40、C=60，指出C最高、无误差线和显著性检验，附[V1]引用。首次连接遇到环境代理TLS连接错误；重试后连接成功，但未给页面引用，回答被校验器拦截。增加明确的source_id/输出引用要求并显式关闭思考模式后，完整真实验收通过。没有关闭TLS校验或修改系统代理。

浏览器亦实际生成了两篇独立合成文献的综述，显示证据矩阵和Markdown/JSON下载按钮。界面验收使用临时只读账号，验收后停用。截图位于`logs/research-v3-*.jpg`。普通回归再次通过，见`logs/research-v3-regression.log`。

最终已重启后台前后端，原公网地址保持不变；后端、前端和公网前端健康检查均为HTTP 200，账号模式保留，匿名视觉接口返回401。记录：`logs/research-v3-live-check.json`。刷新页面后按需重新登录。编译检查、pip check、git diff --check和实际密钥/管理员密码在源码、说明及日志中的扫描均通过。

## 文件与接口

主要修改：`client/components/research_workbench.py`、`client/utils/research_api.py`、`server/api/research_routes.py`、`server/core/research_chat.py`、`server/core/research_index.py`、`server/core/llm_chain_factory.py`、`server/utils/logger.py`、`run_services.py`、`.env.example`及验收脚本。

新增`server/core/research_vision.py`、真实视觉验收脚本及本说明。`/research/chat`、`/research/search`支持review；`/research/vision/capability`与`/research/vision/analyze`要求登录并校验文档权限。

参考：[百炼视觉理解](https://help.aliyun.com/zh/model-studio/vision)、[兼容接口与地域](https://help.aliyun.com/en/model-studio/qwen-api-via-openai-chat-completions)。
