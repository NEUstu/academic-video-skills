# 用 Manim 和 Three.js 制作研究动画

以下命令从技能目录运行。示例中的 `work/` 可换成项目输出目录。两个引擎都生成无声 16:9 片段，保留已有文件。重新运行时换一个目录。默认 720p、30 fps、6 秒，支持 `--seconds 2…600`、`--fps 1…120` 和 `--height 180…2160`（高度取 18 的整数倍）。

## 公式变形

准备 Manim Community（验证过 0.20.1），以及包含 standalone、amsmath 等宏包的 LaTeX 环境和 dvisvgm。先打开 [示例公式](../assets/math.json) 对照论文核实定义。只把审阅过的数学片段转录进 JSON，不直接编译来路不明的论文工程或用户宏。输入检查只覆盖语法子集，无法证明公式的数学正确性或提供隔离。

~~~sh
python -m pip install "manim==0.20.1"
python scripts/manim_scene.py --check
python scripts/manim_scene.py --out work --seconds 6
~~~

默认案例令每行是一条观测，X 各列已减去样本均值，n 大于 1。先求样本协方差，再用投影方差选择单位方向，最后得到一维得分。公式链里的 w₁ 是投影方向，z₁ 是投影后的坐标向量。首特征值重复时最优方向可能不唯一。

换公式时复制 JSON，使用 `--input work/my-formula.json`。每步用一个数组保存若干独立配平的 LaTeX 片段。连续两步中写法相同的片段可被 Manim 匹配变形，首段和末段分别高亮。示例用损失函数展开成逐项平方差。

~~~json
{
  "steps": [
    ["L", "=", "\\frac{1}{n}", "\\|y-\\hat y\\|_2^2"],
    ["L", "=", "\\frac{1}{n}", "\\sum_{i=1}^{n}(y_i-\\hat y_i)^2"]
  ]
}
~~~

- 2–16 步，每步 1–24 个片段，每段最多 240 个字符。短片适合每步约 1.5–3 秒，课堂推导可延长。
- JSON 中反斜杠写两次，省略数学模式定界符。不使用导言区、文件命令或自定义宏。脚本中的 `COMMANDS` 列出支持的命令。遇到长式子，应按等价变换拆步，避免缩小后无法阅读。
- `--check` 不需要 Manim，仅检查输入。正式渲染前核实变量量纲、矩阵形状、分母和约束条件，渲染后查看各步停留帧。若本地没有 TeX，可先用符号定义与数值动画完成初稿并标注缺项。

## 三维样本投影

使用 Node.js 20+、本地支持 WebGL 2 的 Chrome 或 Chromium、含 libx264 的 FFmpeg。首次安装锁定的依赖，渲染时由本地模块提供画面，不加载 CDN。若技能目录只读，将 `scripts/three/` 复制到可写的工作区再安装运行。

~~~sh
npm ci --prefix scripts/three --ignore-scripts --no-audit --no-fund
~~~

设置 `CHROME_PATH` 指向浏览器可执行文件，或让脚本在常见位置查找。需要指定 FFmpeg 时可在 PowerShell 运行以下命令。

~~~powershell
$env:FFMPEG = python -c "import imageio_ffmpeg; print(imageio_ffmpeg.get_ffmpeg_exe())"
~~~

输入是 `{"points":[[x,y,z],...],"axis":[ux,uy,uz]}`。提供 2–50,000 个有限、中心化三维向量和一个单位方向。点云整体等比例缩放，旋转至金色轴线接近水平。青绿色点沿正交残差移动，浅色点保留原位置。刻线表示归一化显示距离。轴由调用者提供，渲染器不会重新拟合或验证它是否是 PC1。

在技能内优先使用 `scripts/pca.py` 生成 `cloud.json`。以下命令二选一，第二条命令使用实测文件并同时生成完整增强版。它会自动调用两个引擎，给 Three.js 传递 FFmpeg 可执行文件位置。示例的列名 a、b、c 应替换成经过核实的特征名。

~~~sh
python scripts/pca.py --out simulation --seed 42
python scripts/pca.py --data measurements.csv --columns a b c --out study --enhanced
~~~

仅需投影片段时，可使用第一条命令产生的点云或自己的数据单独运行引擎。

~~~sh
node scripts/three/render.mjs --input simulation/cloud.json --out work --seconds 6
~~~

脚本对三列分别减去样本均值，不做单位方差标准化。量纲不同且研究方法要求标准化时，在上游按论文执行并保存变换参数。独立测试集须沿用训练集均值、缩放和方向。若需要展示偏离训练集中心的测试集，需单独调整显示范围和居中检查，保留相对训练原点的偏移。

绘图前比较轴与论文所用方向，符号相反时统一方向。若需减少点数，先在全量数据拟合，另取固定种子、保留中心关系的展示样本并说明抽样。画面中的点重叠时无法通过目测点数推断频率。

## 合成

在项目故事 JSON 中使用以下两个镜头。假设故事文件、math.mp4、cloud.mp4 位于同一目录。镜头长度不超过素材长度。完整字段见[渲染说明](render.md)。

~~~json
[
  {"kind":"clip","file":"math.mp4","duration":6,"title":"怎样找到第一主成分","caption":"选择投影方差最大的单位方向。"},
  {"kind":"clip","file":"cloud.mp4","duration":6,"title":"从三维到一维","caption":"每个点沿垂线落到同一根轴上。"}
]
~~~

检查片段开始、中段、结束帧。若三维上下文不可用，保留浏览器沙箱，改用同一组点和方向生成二维投影示意，在交付说明中列清渲染方式。
