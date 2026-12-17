# 用 ChatGPT 做匿名美术鉴赏

优先在支持看图的 ChatGPT 新对话中完成美术鉴赏。这个工具仅在本地整理材料、核对回复，不联网、不启动模型、不代填分数。只在允许外发时上传，匿名编号不会移除画面或任务中的敏感内容。

在项目根目录启用虚拟环境。以下示例假定已完成 explore，探索目录为 build/run。已导出盲评包可跳过第一行。每轮使用独立新目录。

```sh
python tools/blind.py export build/run build/blind
python tools/art_review.py prepare build/blind build/art
```

仅向独立评审提供 build/art 内的 task.md 和全部匿名 PNG，保留文件名。请 ChatGPT 按任务逐图评审，返回纯 JSON。若无法对应文件名或看不到全部图，先补齐材料。不要提供私有映射、生成记录、旧票或对照页。将完整回复单独保存到 build/reply.json，保留原始记录。

```sh
python tools/art_review.py import build/blind build/art build/reply.json
python tools/blind.py collect build/run build/blind
```

导入时核对任务、图像、run、batch、逐稿评语和逐页偏好。脚本无法证明评审身份或实际读图情况，Director 应核对评语是否与画面相符。原始导出包须保持不变，collect 还会对照探索目录验证来源。

每稿分别记录焦点、构图、排版、色彩、信息表达和修改建议。逐页偏好及理由写入 ballot.json 的 reason，不改变评审给出的分数或选稿算法。单稿同样需要评价。全页退回时 preferred 设为 null，导入仍保留退回票，collect 会拒绝该轮，须按意见修改后重新探索并另开一轮。已有选票不会覆盖。

收票成功后按原流程执行 select，另做成稿、来源、讲稿和整套节奏终审。
