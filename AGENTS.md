# Personal PPT Studio

先阅读 README.md 和 docs/PIPELINE.md，制作演示时遵循 skills/personal-ppt-studio/SKILL.md。使用项目虚拟环境，运行 npm test 验证渲染内核。用户资料保存在 projects/，构建写入 build/，不得提交私人资料、密钥或生成稿。

- 素材适合生成时可使用当前环境可用的内置生图能力。未经用户授权，不上传材料或调用付费 API。
- 新项目见 docs/PIPELINE.md。按文件划分并行开发范围，主 Agent 负责架构、调度和最终验收。完整演示流程保留八个独立角色，主 Agent 专任 Director，其余七职各用独立上下文。资源不足时按依赖分批，不能合并角色或用固定回放代替独立验收。
- 普通文本和内容执行优先用当前环境实际可用的轻量 Codex 模型，推理强度优先 low。复杂核验和开发按任务选择足够的模型与推理强度。美术盲评由独立 Critic 优先通过支持看图的 ChatGPT 完成，按 [美术交接](docs/ART_REVIEW.md) 操作。当前环境无法调用时，导出匿名包并标为待评，等待外部评审结果。Codex 可核对证据和成稿，但不得代填美术评语、评分或偏好。
