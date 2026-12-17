# 按 ID 修订与恢复

在仓库根目录激活虚拟环境。输入目录需有原生 semantic.json、layout.json 和引用图片。历史目录请选空目录，以下示例用一次性目录，不改动原项目。

```bash
history_dir=$(mktemp -d)
python tools/revise.py init "$history_dir" projects/my-deck --theme academic
cat > "$history_dir/patch.json" <<'JSON'
{
  "edits": [
    {"slide":"s1","id":"b4","content":{"text":"JPEG 参数"}},
    {"slide":"s1","content":{"notes":"讲解不同质量参数的影响。"}}
  ],
  "locks": {"s2":["content","layout","assets"]}
}
JSON
python tools/revise.py apply "$history_dir" "$history_dir/patch.json" --render
python tools/revise.py check "$history_dir"
python tools/revise.py restore "$history_dir" v0001
```

每次成功写入新版本 v0001、v0002 等。每版的 project/ 保存输入快照，dist/ 保存 deck.pptx、场景、SVG 和验证报告。init 和 apply 各自加 --render 才会用 LibreOffice 导出 PDF 和预览。check 可加版本号，默认检查最新版本。restore 复制指定完整版本的输入、锁与所有输出为新版本，允许最新版本有手改。请另存手改文件，工具不会合并 PowerPoint 编辑，也不会覆盖旧版本。

## 补丁规则

- edits 按顺序执行，每项只写一个层。content 可更新页标题和备注，指定 id 则更新语义块字段，包括文字样式。layout 指定区域 ID，例如 `{"slide":"s1","id":"b4","layout":{"box":[64,220,500,104]}}`。数组整体替换。保留原有 ID、块类型和页序。
- locks 按页列出该页下一版的全部锁，未列出的页沿用原锁。解锁用 `{"locks":{"s2":[]}}`，之后另发补丁。锁按输入层生效，改文案后仍须检查断行。
- files 将项目内路径映射到补丁旁的本地文件。例如 `{"files":{"assets/cover.jpg":"new.jpg"}}` 会影响全部引用页，其中任一页锁定素材就会拒绝。仅换单页时可用 `{"edits":[{"slide":"s1","id":"b2","assets":{"src":"assets/alternate.jpg"}}],"files":{"assets/alternate.jpg":"new.jpg"}}`。快照仅收录当前引用的图片和声明的来源。
- init 可加 --sources sources.json，内容如 `{"s1":["facts/data.csv"],"s2":["facts/data.csv"]}`，路径相对原项目。后续通过 files 更新快照中的来源，内容锁保护对应来源。原目录后续变更不会自动同步。来源变化会触发关联页重编译，文案和数据仍须编辑者核对并在 edits 中更新。

## 检查范围

manifest.json 的 dirty 和 reused 记录重新编译与复用的页。哈希包括页内容、布局、依赖文件、主题、引擎、修订工具和依赖锁文件。未改页复用场景与 SVG，全套重新封装 PPTX 并验证。字体或运行环境变化后请重新初始化。跨版本按页缓存不替代事实核验、视觉审查或独立终审。

版本摘要用于检测文件增删与内容变化，不能认证作者或抵御同时改写摘要。请在版本目录外保存补丁，避免并发写入同一历史。若只有首版且已被改动，请从原始输入在新目录重新初始化。

## 工作台与页序

每版的 manifest.json 按展示顺序记录 order。补丁可含完整页 ID 数组，例如两页项目用 `{"order":["second","intro"]}`。不能缺页、加页或重复。仅重排时复用各页场景和 SVG，重新导出按新页序排列的整套文件。页内手写的页码不会自动更新。dist/deck.html 提供离线预览，使用 --render 时还可对照实渲染图。

init 可用 `--theme-file 路径/theme.json` 代替 --theme，格式参考 themes/academic.json。主题保存为各版根目录下的 theme.json，后续修改外部主题文件不影响当前历史。apply 与 restore 可加 `--expected v0001`，防止把旧页面的修改写入已前进的历史。

以下接口供本机工作台调用，history 固定为当前项目的历史目录。保存时传入加载页面时的版本号，冲突后刷新再确认修改。

```python
from revise import initialize, latest, checked, apply_patch, restore

first = initialize(history, project, theme_file=theme_path, render=True)
current = latest(history)
manifest = checked(current)
updated = apply_patch(history, {"order": manifest["order"][::-1]},
                      expected=current.name, render=True)
restored = restore(history, first.name, expected=updated.name)
```

initialize 可另传 sources 文件路径。内存补丁只支持 edits、locks 和 order，替换文件通过本地 CLI 完成。latest 只定位最新目录，读取版本内容前应先调用 checked。历史目录下的版本编号须从 v0001 起连续，整套迁移时请保留全部版本。
每套新历史会记录独立标识，混入另一套历史的同编号后续版本会被拒绝。
