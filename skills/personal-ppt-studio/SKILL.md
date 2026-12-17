---
name: personal-ppt-studio
description: 在 Personal PPT Studio 仓库内把授权材料编成带证据索引、讲稿与可编辑图表的演示，或复核已有工作流项目。适用于需求整理、故事板、构建和导出审查。
---

从仓库根目录工作。先读 README.md 和 docs/PIPELINE.md。已有 semantic.json 和 layout.json 的项目可直接用 studio.cjs，保留用户手工布局。

V1.0 新项目采用[制作与交付流程](../../docs/PIPELINE.md)，从原生输入编辑参见[本地工作台](../../docs/WORKBENCH.md)。V0.3 默认执行 [关键页盲评与整套验收](references/visual.md)。沿用下方分工及输入规范，第 5 步改用 explore 和 select 两阶段构建。仅在复现 V0.2 时直接运行 team.py。

1. 依照 [角色分工](references/roles.md) 由主 Agent 专任 Director，其余七职各用独立上下文，每个角色只负责自己的交接文件。按 AGENTS.md 并行调度，普通文本和内容执行优先使用实际可用的轻量 Codex 和 low 推理强度，复杂核验与开发按需选择。美术盲评优先交给支持看图的 ChatGPT，无法调用时按 [美术交接](../../docs/ART_REVIEW.md) 导出匿名包并等待评审。自然语言制作任务执行 [多 Agent 交付流程](references/review.md)。
2. 自然语言项目按 docs/PIPELINE.md 的要求写入 projects/ 新目录。明确受众、场景、目标、页数与时长。auto 推断非关键项并记录假设，guided 在大纲和设计方向征求意见，expert 保持用户指定阶段不变。遵守用户已有决策。
3. 只用获授权资料。将可分享的摘录整理成独立 JSON，逐项核对数字、单位、口径、原文位置。核验完成才写入文件摘要和 verified。证据不足时标 pending 并报告缺口。禁止用模拟材料冒充实测。工作流会复制整个来源文件，提前移除无关隐私。
4. 根据 brief.json 和 evidence.json 编写 storyboard.json，使用稳定页 ID，注明过渡和秒数。逐页核对讲稿能否在时限内讲完。保持上屏要点和讲稿分离。
5. 激活 .venv，V0.2 回放运行 python tools/team.py projects/项目名 --out build/新版本名。已有三份结构化输入的固定回放仍用 tools/workflow.py 和 --render。只在新目录发布。按 reviews/review.json 的页序打开 dist/previews，复查数据、单位、图例、截断和备注。把问题定位至页和元素并另存复核记录。修订上游后用新目录复验。
6. 给出成品、预览、证据链及未验证范围。保留自动报告初始状态，独立复核和最终验收另存。对外分享前确认来源和讲稿的可见范围。
