# 从需求到交付

先在仓库根目录执行 `source .venv/bin/activate`。本地命令不自行调用模型。每轮用独立目录，保留旧票、旧稿和版本。原始资料、模型回复和历史版本放在不入库的 projects/。build/ 只放可替换的构建。

## 1　需求与分工

Director 按[角色说明](../skills/personal-ppt-studio/references/roles.md)把需求拆给七个独立角色，在 projects/my-input 中写入 request.md 和七份 JSON。整理文字、搬运已核验数据和填表用可用的轻量 Codex，事实冲突、叙事和构图单独判断。明确听众、场合、总时长、讲完后希望对方采取的行动。先确定经授权的资料和哪些内容能对外展示。复用历史风格前先征求用户确认。

- 需要模板时先按[模板说明](TEMPLATE.md)提取。把借用的 theme.json 放入交接目录，art_director.json 的字体须一致，brief.theme 仍指定基础主题。保留原生母版会改变成稿，必须另行渲染和审查。
- Strategist 可给需要保持构图的页面指定同一个非空 comparison 字符串。算法在前三页内寻找最近的同组页，对照时不因同组复用布局扣分，改变构图扣 4 分。与其他页的相邻重复和阅读负担仍计入。
- 由 Art Director 指定方向，Designer 在 directions.json 按关键页 ID 写两个构图方案，Illustrator 交付引用的图片与来源。未指定的关键页沿用内置两种备选。普通页保留原稿。

## 2　配图与视觉方向

在交接目录中创建 directions.json，引用的图片放入 assets/。

每个方案写 concept 说明视觉重心与阅读路径，boxes 按元素 ID 设置 [x,y,宽,高]，单位为 1280×720 画布像素。未写的元素沿用原位。styles 可改文字 style、align、tone。可选 artwork 指定 box、image、image_sha256、kind 和 origin。图片等比完整放入框中，构图需要裁切时先另存裁片。使用 sha256sum 核对新文件。不要在来源中写入私密提示词。

需要独特的概念图、场景或风格统一的插画时，先写明主体、视角、光线、色调、目标比例、视觉焦点和预留文字区，再由 Illustrator 调用可用的内置生图工具。避免将标题、精确数据、表格和品牌文字画入图中。保存授权的 PNG 或 JPEG，生成图标记 generated，授权供图标记 supplied。生成素材只做表现，不作事实证据。若缺少生图能力，优先使用已授权素材，缺失的必要素材保持待补。不能直接上传用户资料或静默启用付费 API。

## 3　生成、暂停与继续

下例使用已有交接作演示。将最后的输入目录换成新项目即可复用。

    python tools/pipeline.py start build/run-01 projects/my-input
    python tools/pipeline.py status build/run-01

只把 chatgpt/ 中的 task.md 和匿名 PNG 交给获授权的独立 ChatGPT 评审，不传整个项目。匿名编号不会清除图片中的敏感文字。见[评审格式](ART_REVIEW.md)。拿到完整回复后执行

    python tools/pipeline.py resume build/run-01 --reply projects/reply.json
    python tools/pipeline.py status build/run-01

已收票但中途构建失败时可不带 --reply 继续。任一页全部退回时按评语修订原始交接，在新目录重新 start。comparison.html 展示入选结果，检查美术偏好和算法选稿的分歧。整套终审前也要打开 final/dist/deck.html，对照 SVG 和 LibreOffice 回读图，核对可见文字与图表。HTML 无讲稿，讲者备注应在原生稿中复核。

## 4　分支编辑与复审

无需修改可直接进入第 5 步。需要在已选稿上精调时执行

    python tools/pipeline.py branch build/run-01 projects/edit-history
    python tools/workbench.py projects/edit-history --render

参见[工作台](WORKBENCH.md)与[版本说明](REVISION.md)。已具备原生 JSON 或[从 SVG 导入](SVG.md)的项目可直接用 revise.py init 初始化，跳过选稿分支。工作台归档含输入、来源和备注，不等同正式交付。章节调整后先核对页码、过渡与时间。新增或改变事实时回到研究和编辑环节重新核验。

复审使用新目录。为需要固定当前编排的已渲染版本准备 context.json，例如单页项目可写

    {"audience":"一线员工","rubric":"能否辨认最重要的操作","pages":{"s1":{"question":"先做什么？","beat":"引入任务"}}}

pages 须完整覆盖该版本的每个页面 ID。各页以当前画面作为单稿匿名送审，不覆盖编辑结果。要继续比较多个方向时返回第 2 步。

    python tools/pipeline.py resubmit build/recheck-01 projects/edit-history/v0002 projects/context.json
    python tools/pipeline.py resume build/recheck-01 --reply projects/new-reply.json

## 5　独立终审和交付

由 Critic 按[终审格式](../skills/personal-ppt-studio/references/review.md)将逐页意见、PPTX 摘要及 rhythm_review 写入本轮 final/reviews/critic.json。修订稿参考 snapshot/manifest.json、final/semantic.json、final/dist/previews 和对应原始资料。用 dispatch.py 查看未解决的问题。以下命令中的目录应指向本次通过审查的那一轮。

    python tools/pipeline.py release build/recheck-01

release/ 包含 PPTX、PDF、总览、HTML、独立 SVG、验收记录和适用的选稿记录。工具校验文件关联、评语结构和问题状态，不认证评审身份。正式对外发送前检查备注和来源的可见范围。
