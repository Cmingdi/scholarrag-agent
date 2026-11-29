# 开发交付报告
日期：2026-11-05；版本0.4.0。项目已在本机及原公网试用入口运行。核心科研闭环通过合成真实模型验收；不宣称整份企业级需求所有细项全部完成。
独立分支feature/scholarrag-agent-20261105；未提交或推送远程。开发前目录已有修改，已保留基线ZIP和catalog备份，位于忽略的logs目录。没有删除私人文档或做破坏性迁移。

## 实际完成
新增会话持久化与有预算的连续研究状态、确定性指代澄清、流式事件/取消/再生成、证据定位/失效处理/模型与人工分离核验、可编辑证据矩阵、图表自动候选和目录检索、确认式Qwen图表观察、图文综述、单一LangGraph持久工作流、四格式导出、隔离与可复现评测。前端整合为10工作区，保留旧阅读入口。
修复SQLite saver与aiosqlite0.22.1兼容问题（固定0.21.0）、中文图号边界、缺失图号误召回、模型复核JSON映射、非管理员知识库所有者列表、PyMuPDF原生并发调用及旧引用失效显示。

## 依赖
项目专属Python3.12虚拟环境。新增LangGraph0.6.11、langgraph-checkpoint-sqlite3.0.1、aiosqlite0.21.0、python-docx1.2.0；开发检查ruff0.14.4、mypy1.18.2。完整依赖见requirements-lock.txt；安装/检查未覆盖其他Python环境。

## 文件
主要新增server/core/scholar_{store,agent,figures,matrix,eval}.py、pdf_runtime.py、server/api/scholar_routes.py、client/components/scholar_workbench.py，以及评测/验收脚本、Dockerfile/compose.yaml和七份文档。
主要修改main.py、research_index.py/research_vision.py/research_store.py、research_routes.py、llm_chain_factory.py、research_workbench.py、依赖模板。与开发前ZIP比较的完整路径清单见logs/scholar-change-manifest.json（包含交付生成脚本）。Git中还有部署阶段已有的修改，不能全部归为本轮新增。

## 验证与遗留
11项单元测试、Mock集成、旧功能回归、前端和独立进程重启通过；DeepSeek12/Qwen3次合成真实验收通过，达到本轮授权上限后停止自动真实调用。完整命令与原始证据见TEST_REPORT.md。
独立小样本检索评测未证明融合优于基线，负向结果保留。图表候选是启发式，自动矩阵仍以摘录为主，无视觉Embedding/神经重排/完整OCR/生产HA/SSO/人工质量金标准。Docker仅静态检查，Word未做出版级视觉验收。
后续优先级：真实公开论文盲测与人工标签→融合排序/元数据结构化→复杂图表版面与OCR→生产负载与安全验收。收费真实评测或私人论文外发须重新授权。
