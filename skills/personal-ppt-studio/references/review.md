# 自然语言需求到独立复验

Director 保存需求原文为 projects/新项目/request.md，标明授权资料和假设。auto 推断非关键项，guided 在大纲和设计方向确认，expert 保持用户锁定阶段。已有明确决策就沿用。设计变更事先征求用户许可。禁止未经同意合并角色、更改设计或推进版本。

## Director 调度

1. Director 读取 [八份角色说明](roles.md)，生成 director.json。按 AGENTS.md 为每个专业角色创建独立上下文。普通文本和内容执行优先用实际可用的轻量 Codex 和 low 推理强度，复杂核验和开发按需调整。美术盲评按 [视觉流程](visual.md) 单独交接。仅传该角色的任务和必要资料。并发不足时分批启动。
2. Researcher、Strategist、Art Director 并行核验原始资料、叙事结构和设计约束。Director 检查依据和观点一致后再放行。未核验材料不得进入编辑。
3. Editor 拟稿，Designer 选择现有版式，Illustrator 准备可编辑图表或素材。可以并行起草，编辑稿就绪后由 Designer 核实排版。每个角色只写其名下的 JSON。不得混入私人材料。图片位于 assets/ 单层路径，附 image_sha256。
4. 用 python tools/team.py 项目目录 --out 新版本目录 合并七份上游 JSON，调用原工作流实际渲染。检查 handoffs/ 和 dist/。将需求、证据与构建路径交给独立 Critic，禁止导演代审。
5. 用 python tools/dispatch.py 构建目录 查看按 owner 分类的任务。Director 将问题发回对应 Agent，保留旧目录。若涉及设计变动，先取得用户许可。上游改动后重查依赖、重新构建并送同一 Critic 复验。

## 独立 Critic 任务

交给未参与编写的子 Agent 原始需求、证据和构建目录。不提供预设结论。复验时附上一轮问题。只允许新增该构建的 reviews/critic.json。无法独立审查时明确标记待审。

1. 读取 dist/verification.json 和 trace.json，按页打开 dist/previews 下所有 PNG。对照原文、讲稿、数据、单位和听众任务，检查缺字、遮挡、断行及对比度。
2. 用 sha256sum dist/deck.pptx 记录当前版本。按页序写 pages，每页一个 slide 和非空 note。issues 只放尚未解决的问题，每项填写 slide、element、problem、fix 和 owner。owner 使用责任角色的小写标识。element 取自 semantic.json，讲稿用 notes。若存在验证警告，逐条核查后在 warning_review 中写出结论。
3. 以下为单页结构示例，实际摘要用本轮 PPTX 的 SHA-256。通过时 issues 是空数组。

    {
      "reviewer": "critic",
      "deck_sha256": "<本轮文件摘要>",
      "pages": [{"slide": "intro", "note": "核对了首屏标题和原始需求。"}],
      "issues": [{"slide": "intro", "element": "title", "problem": "遗漏旧预算", "fix": "补充原上限并复查换行", "owner": "editor"}]
    }

4. 仍有问题就退回相应角色，按页和元素修改上游，保留原版本，重新核验并在新目录构建。复验逐项写明修复结果并重看全套。
5. 主 Agent 验收成品、证据与报告，再运行 python tools/accept.py build/已审版本 --out build/新交付目录。初始 reviews/review.json 保持原样，最终结论见 critic.json 和交付目录中的 acceptance.json。摘要能识别陈旧 PPTX，不能证明审查者身份或判断事实真伪。
