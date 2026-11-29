# 测试与验收报告
日期：2026-11-05；最终可用结果以logs中的JSON及日志为准。

| 检查 | 实际结果 | 证据 |
|---|---|---|
| 单元测试 | 11项，0失败/错误，0真实调用 | logs/scholar-units.json/.log |
| 本地集成 | PASS，13组场景，Mock LLM+真实PDF/Embedding/Chroma | logs/scholar-integration.json/.log |
| 旧功能回归 | PASS | logs/scholar-legacy-regression.log |
| Streamlit导航、澄清、取消 | PASS，10工作区，0真实调用 | logs/scholar-ui.json/.log；scholar-legacy-ui.log |
| 独立Windows进程重启 | PASS，会话和待澄清checkpoint恢复 | logs/scholar-process-restart.json/.log |
| 真实DeepSeek/Qwen | PASS（修复后续验）12/3次 | logs/scholar-real.json；scholar-real-completion.log |
| 固定检索评测 | PASS（完成测量，不等于提升） | logs/scholar-evaluation.json |
| mypy | 7核心文件通过（follow-imports=skip，不检查第三方源码） | logs/scholar-typecheck.log |
| Ruff F/compile/pip check | 最终检查见scholar-final-checks.log | logs/scholar-final-checks.log |
| Docker | 静态配置检查通过，未运行 | 本机无Docker |

## 完整连续任务
真实合成三论文上传和本地索引→主要结论→第二篇与第一篇比较→指代澄清→自动Figure3候选→确认发送Qwen→第三篇追问→跨论文矩阵→含个人视觉观察的综述→Markdown/JSON/CSV/Word→会话/待确认状态重载。已执行。来源可返回原文/页码，跨用户访问拒绝。
真实模型语义复核首次测试出现JSON无法映射的断言失败，原始失败保留于logs/scholar-real.log；修复预期ID及安全降级后，在剩余授权调用内复验通过，不隐瞒初始失败。

Mock集成另外覆盖：缺失Figure99拒绝、模糊指代、中断恢复、图像拒绝发送、生成期间取消、供应商错误分类、版本冲突、重生成、来源删除后失效/隐藏原文、会话/文献集合隔离。长历史45轮预算打包在单元测试覆盖；不是45轮真实LLM对话。
独立进程重启用18081测试端口，两次不同Uvicorn进程，未操作生产端口。Word用python-docx打开验证，未做视觉排版评审。

## 复现命令（项目根目录）
```powershell
.\.venv\Scripts\python.exe scripts/test_scholar_units.py
.\.venv\Scripts\python.exe scripts/check_scholar.py
.\.venv\Scripts\python.exe scripts/check_research_upgrade.py
.\.venv\Scripts\python.exe scripts/check_scholar_process_restart.py
.\.venv\Scripts\python.exe scripts/evaluate_scholar.py
```
默认check_scholar不调用真实模型。不要再次执行--real或finish_scholar_real.py：本轮收费测试预算已经用完，重跑需要新授权。UI脚本依赖专用测试账号，交付时账号已停用，需由管理员重新准备测试身份。

最终重启后：本机/docs、Streamlit健康接口、公网入口均HTTP200，见logs/scholar-final-health.json；该检查只证明当前服务可访问，功能证据在上表。实际浏览器图表库截图：logs/scholar-final-ui.jpg。
未验收：私人论文大规模质量、生产压测、SSO、复杂版面/OCR全覆盖、容器运行。合成测试不能代替上述验收。
