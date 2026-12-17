# V0.3 关键页盲评与整套验收

按 [八角色协议](roles.md) 独立派工，沿用 [V0.2 交接与终审](review.md) 的职责。Director 保留需求和用户锁定的设计。涉及设计变动先取得明确许可。以下步骤取代 V0.2 的直接构建步骤。

1. Strategist 在每个 slide 写 key 布尔值和 beat 字符串。标出需要比较的关键页，普通页默认 false。Art Director 在 art_director.json 写 rubric，说明具体阅读目标和不可误读的信息，不含作者、方案名或偏好排序。Editor、Designer、Illustrator 核对同一内容在不同布局中的表达。封面和关键页应提出可比较的原创构图，每稿明确主图或视觉焦点、阅读顺序及观众要完成的阅读任务。
2. Director 运行 python tools/visual.py explore 项目 --out 新的探索目录。用 python tools/blind.py export 探索目录 独立新目录，根据 [美术交接](../../../docs/ART_REVIEW.md) 准备匿名包。Critic 优先用支持看图的 ChatGPT 新对话，仅接收匿名任务和全部匿名 PNG。禁止提供生成对话、设计来源、代码、映射表或既有评分。无法在当前环境调用 ChatGPT 时，保留本地匿名包并标为待评，等待外部评审。未经用户授权不得上传。不得用 Codex 代填美术评语、评分或偏好。
3. Critic 按页查看每张图，比较构图、图像焦点和阅读任务的完成度，检查层级、数据可读性、断行、留白和对比度。缺失关键信息、事实错误、严重截断或遮挡必须退回。单稿也要评，同页可退回全部候选。收到完整回复后按美术交接导入，再运行 python tools/blind.py collect 探索目录 独立新目录。收票使用硬链接冻结，要求本地文件系统支持硬链接。
4. 评分范围 0 到 100。pass 决定能否入围。任何一页全被退回，按问题交回责任角色修改，换新目录探索并重新盲评。保留每轮材料和最佳可用版本，同页建议最多三轮。禁止自动填票或因分高忽略错误。
5. 盲评结束后 Director 执行 python tools/visual.py select 探索目录 --out 成稿目录。核对 reviews/selection.json 中的选择、退回理由、密度、相邻布局、讲解预算与成稿预览。检查 rhythm.stability 中 close 为真的页，排除该页入选稿后整套得分下降不超过 2 分，需着重核对阅读顺序和信息传达。评分仅辅助选稿。
6. 此时才给 Critic 原始资料、手稿和成稿。按 [终审协议](review.md) 检查实际预览和讲稿，在 reviews/critic.json 中另写非空 rhythm_review 说明全套节奏。Director 用 dispatch.py 分派问题，复验通过后用 accept.py 放行。可运行 compare.py 在盲评结束后生成本地对照页，不得把它用于盲评输入。
