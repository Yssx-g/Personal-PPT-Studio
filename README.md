# Personal PPT Studio 1.0.0

本地演示制作工作流。以结构化交接或原生项目为输入，支持候选渲染、外部美术评审、局部编辑、版本恢复与多格式交付。先看[完整流程](docs/PIPELINE.md)，首次安装见下方 Linux 安装。

| 目标 | 入口 |
|---|---|
| 从需求制作并送审 | [分工与流水线](docs/PIPELINE.md) · [ChatGPT 匿名评审](docs/ART_REVIEW.md) |
| 编辑已有项目 | [本地工作台](docs/WORKBENCH.md) · [按 ID 修订](docs/REVISION.md) |
| 使用已有版式 | [模板和母版](docs/TEMPLATE.md) · [SVG 输入](docs/SVG.md) |
| 查看演示 | 打开 dist/deck.html，按方向键翻页，选择“对照”检查两种渲染 |
 
## Linux 安装

准备 Node.js 22.12+（实测 24）、npm、Python 3.10+、fontconfig、Noto Sans CJK SC。导出 PDF 和 PNG 预览时需要 LibreOffice Impress 和可用的 soffice 命令。

Arch Linux 可用以下命令安装系统依赖。

    sudo pacman -S --needed nodejs npm python python-pip fontconfig noto-fonts-cjk libreoffice-fresh

进入解压后的项目根目录，首次安装依赖通常需要联网。运行时没有 API 密钥要求，也没有模型请求。

    python3 -m venv .venv
    source .venv/bin/activate
    python -m pip install -r requirements.txt
    npm ci
    fc-match 'Noto Sans CJK SC'
    npm test

## 使用自己的项目

本仓库只分发工作流。将私人资料放在已忽略的 projects/ 下。文档中的项目路径需要替换为实际输入。

从需求开始时，按[角色分工](skills/personal-ppt-studio/references/roles.md)准备 projects/my-input/request.md，在同一目录放入 director.json、researcher.json、strategist.json、editor.json、art_director.json、designer.json 和 illustrator.json。按[流水线说明](docs/PIPELINE.md)启动并完成评审。

已有原生项目时，将 semantic.json、layout.json 和引用的素材放在 projects/my-deck/ 下，字段定义见 [schemas](schemas/)。

    npm run build -- --project projects/my-deck --render
    npm run verify

默认输出到 build/demo。省略 --render 可跳过 LibreOffice 渲染。每次构建可用 --out 指定新目录，verify 脚本检查默认目录。
