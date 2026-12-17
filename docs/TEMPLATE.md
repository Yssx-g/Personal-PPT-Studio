# 从 PowerPoint 文件复用样式或母版

使用本机 Python 虚拟环境，在项目根目录运行。请将有权复用的模板副本放在 projects/template.pptx。每次为模板工具选择新目录，源文件和生成稿都保持原样。

## 提取主题并检查兼容性

    source .venv/bin/activate
    python tools/template.py projects/template.pptx --out build/template-info

默认 `--mode style` 沿演示文稿的关系读取全部母版和关联布局。打开 `template.json` 查看尺寸（EMU）、母版名称、占位符类型与索引、布局、主题配色、标题和正文字体。母版和布局的编号按文件内的列表顺序从 1 开始。多母版文件默认取第一套样式，用 `--master 2` 切换。兼容性检查针对选中的母版，`warnings` 记录降级情况，`preserveBlockers` 列出保留母版的已知阻碍。损坏的核心关系或无法解析的主题会终止提取。

`theme.json` 可独立调整。背景优先读取母版纯色，其他颜色依据颜色映射提取主文字、辅助文字和第一强调色。优先选用已安装且支持简体中文的主题正文字体，依次检查 Hans、东亚与西文字体。未匹配时使用 minimal 的字体。字号沿用 Studio 的层级。渐变、图片背景、色彩变换和单页手动设置无法完全映射到四种颜色。样例使用 Office 主题并在页面上直接指定颜色，因此提取的配色与原页面会有差异。

    node studio.cjs --project projects/my-deck --theme-file build/template-info/theme.json --out build/styled --render

只借鉴风格时到此即可。检查文字对比度、换行与图片位置。

## 保留原生母版

    python tools/template.py projects/template.pptx --mode preserve \
      --deck build/styled/deck.pptx --out build/with-master

`preserved.pptx` 使用源文件的母版、主题、所有关联布局和受支持的内嵌图片。工具清除 Studio 生成的独立页面背景，使每页继承所选布局的背景。默认优先选择空白布局，其次选择无占位符的布局。可用 `--layout 2` 指定全部页面使用第二个布局。原生文字、图表和图片保留生成稿中的位置，不自动填充占位符。页面内容仍可能遮挡母版图案。

保留模式面向未经手动修改的 Studio 生成稿。源模板须是单母版，尺寸为 12192000 × 6858000 EMU，使用标准 slideMaster1、theme1 和数字编号的布局部件。母版相关资源仅支持内嵌 PNG、JPEG，外链、其他媒体和不支持的关系会阻止保留。工具仅处理常规 Office Open XML 文件，解压后总量上限为 256 MiB。兼容性检查不能证明所有 Office 版本的实际显示效果一致。

请在 PowerPoint 或 LibreOffice 中重新打开 `preserved.pptx`，逐页核对背景、标志、图表颜色、留白和对比度。原构建目录中的预览及验收记录仅对应加母版前的生成稿。保留模式独立输出，需单独渲染和审查。

    soffice --headless --convert-to pdf --outdir build/with-master build/with-master/preserved.pptx

## 离线回归

    python -m unittest discover -s tests -p test_template.py

安装 LibreOffice 后，测试会渲染一份带亮绿色母版背景的测试副本，检查页数、文字和背景像素。
