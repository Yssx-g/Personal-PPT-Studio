# 用静态 SVG 制作可编辑幻灯片

激活项目虚拟环境后，在项目根目录运行以下命令。请先准备自己的 projects/svg/cover.svg。

```bash
python tools/from_svg.py projects/svg/cover.svg --theme minimal --out build/svg-project
node studio.cjs --project build/svg-project --theme minimal --out build/svg-result --render
```

第一步需要新目录。多份 SVG 用空格分隔，按命令行顺序每份一页。第二步用相同主题生成 `build/svg-result/deck.pptx`。默认主题是 academic。导入后可以在 semantic.json 改文字和讲稿，在 layout.json 改位置和尺寸。每个文本框、矩形和线条都独立可编辑。示例中的柱子是矩形，没有关联数据表。

## 输入约定

- 每页 UTF-8，最多 2 MB。根元素使用标准 SVG 命名空间和 `viewBox="0 0 1280 720"`。可省略 width、height，填写时须为 1280、720。坐标和尺寸均用无单位十进制数。透明画布落在主题底色上。
- 可选一个 title 和一个 desc，分别作为页标题和讲稿。无标题时用文件名去掉扩展名。首页标题兼作整套标题。允许只有 id 属性的 g 分组，导入时展开。图形和文字可用英文字母开头的唯一 id，后续允许字母、数字、下划线及短横线。缺省按绘制顺序分配 b1、b2 等，避免与显式 id 重名。
- rect 只用 x、y、width、height、fill。矩形按背景处理，保留绘制顺序，允许文字叠放。请检查后画的矩形有没有遮住内容。line 只用 x1、y1、x2、y2、stroke、stroke-width，可省略线宽，默认 1。只支持水平或垂直实线，opacity 如填写只能为 1。
- rect 和 text 需指定 fill，line 需指定 stroke。颜色必须匹配所选 `themes/*.json` 的 bg、ink、muted 或 accent 六位十六进制色值。字体默认取主题，可在根元素或 text 上显式填写相同的 font-family。
- text 使用 x、y 表示首行基线锚点。text-anchor 支持 start、middle、end。建议指定 data-width 作为文本框宽度，省略时沿对齐方向扩展至画布边界，居中则取左右可用空间较小值的两倍。过宽可能造成框重叠。顶边取基线减 1.2 倍字号，每行高 1.4 倍字号。多行用连续 tspan，每行单独写 x、y，横坐标相同，基线间距为 1.4 倍字号，外层 text 省略坐标。xml:space 可设 preserve 保留内部连续空格，避免尾空格、制表和换行。
- font-size 必填。四套内置主题的常规字重（默认、400 或 normal）对应 22、26、30。粗体（700 或 bold）对应 32、44、68、76。44 号标题只允许一行。

不支持任意 SVG 往返转换。脚本、CSS、外部资源、图片、路径、变换、渐变、动画、注释、DTD 及未列出的绘图属性会导致导入失败。导入工具先检查格式和页面范围。构建阶段再检查文字是否放得下，以及非背景元素之间是否重叠。建议核对真实渲染，尤其是字体替换、基线位置和断行。导入与构建不替代完整工作流的选稿和验收。
