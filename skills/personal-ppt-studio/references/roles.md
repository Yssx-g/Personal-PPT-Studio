# 八角色职责与交接

完整验收由主 Agent 专任 Director，其余七职各用独立上下文。Critic 负责独立美术盲评和成稿终审，两次评审分别交接。美术盲评优先通过支持看图的 ChatGPT 完成。角色标识与文件名一致。

- [Director](roles/director.md) · 需求原文、已授权资料、设计稿与用户约束
- [Researcher](roles/researcher.md) · request.md、director.json 与授权材料
- [Strategist](roles/strategist.md) · 需求、资料清单和研究结果
- [Art Director](roles/art_director.md) · 受众、场景、现有主题和设计约束
- [Editor](roles/editor.md) · 已核验的 researcher.json、strategist.json、视觉约束
- [Designer](roles/designer.md) · 故事板、视觉规范、编辑稿和可用版式
- [Illustrator](roles/illustrator.md) · 研究记录、原始数据、故事板与视觉规范
- [Critic](roles/critic.md) · 原始需求、证据、实际渲染文件与上一轮问题（如有）
