# Academic Video Skills · 学术可视化与视频制作

把一篇论文、一段模型代码和一张实验结果表，做成能逐镜核对的科研讲解视频。四个可独立安装的 Codex Skills，覆盖学术可视化、人文纪录片、科技科普和科研成果展示。

[查看 30 秒 PCA 样片](docs/pca.mp4) · [中文字幕](docs/pca.srt) · [安装](#安装) · [用自己的材料](#用自己的材料) · [English](docs/english.md)

![主成分分析示例，从 Manim 公式推导过渡到 Three.js 点云正交投影](docs/pca.webp)

**这条投影轴能保留多少信息？** 上图取自真实渲染的样片。Python 用种子 42 生成 112 个三维模拟点，逐列中心化并计算主轴。Manim 展示投影方差，Three.js 绘制同一批点落到主轴上的过程。第一主成分保留约 **79.27% 的样本总方差**。这个数字只描述这次模拟，不能据此推断预测准确率。

## 选哪个 Skill

| 你想让观众看懂什么 | 调用 | 最合适的场合 |
|---|---|---|
| 论文的方法怎么工作，结果能支持什么结论 | [`$academic-video`](skills/academic-video/SKILL.md) | 数学建模、算法教学、论文解读、研究组会 |
| 为什么买了票，即使想走还要坐到散场 | [`$humanities-video`](skills/humanities-video/SKILL.md) | 心理学、人文故事、知识类自媒体 |
| 为什么在纸上随机撒点可以估计圆周率 | [`$tech-explainer-video`](skills/tech-explainer-video/SKILL.md) | AI 与软件科普、课堂演示、科学原理动画 |
| 方案解决了什么问题，依据是什么，仍有哪些局限 | [`$research-showcase-video`](skills/research-showcase-video/SKILL.md) | 答辩、挑战杯、大创路演、视频摘要、会议开场 |

| 电影票与沉没成本 | 蒙特卡洛撒点 | 客流预测与漏报 |
|:--:|:--:|:--:|
| ![电影票动画](docs/ticket.jpg) | ![随机采样动画](docs/monte.jpg) | ![四段模拟中的高峰漏报](docs/transit.jpg) |
| [叙事设计](skills/humanities-video/references/directing.md) | [10 个选题的镜头设计](skills/tech-explainer-video/references/mechanisms.md) | [四段模拟的逐项核算](skills/research-showcase-video/references/evidence.md) |

## 安装

已有 Codex 时，可直接在新对话中提出安装请求。

~~~text
请从 https://github.com/NEUstu/academic-video-skills 安装 skills/ 下的四个 Codex Skills。
在我的项目环境里检查渲染依赖，并用 academic-video 的 PCA 模拟示例输出预览。
~~~

也可以克隆后本地安装。建议 Python 3.11 或更新版本。以下命令从仓库根目录运行。

~~~sh
git clone https://github.com/NEUstu/academic-video-skills.git
cd academic-video-skills
python tools/install.py
~~~

默认安装至 `$CODEX_HOME/skills`，未设置时使用 `~/.codex/skills`。仅需学术版可改用 `python tools/install.py --only academic-video`。用 `--dest` 指定其他目录。遇到同名目录会停止，更新前请保留自己的修改。安装后重启 Codex 或开启新会话检查技能列表。

### 准备渲染环境

安装器只复制技能。以下命令在当前项目的 Python 虚拟环境里运行。Windows PowerShell 可用 `python -m venv .venv` 和 `.\.venv\Scripts\Activate.ps1`。macOS / Linux 可用 `python3 -m venv .venv` 和 `source .venv/bin/activate`。

~~~sh
python -m pip install -r requirements.txt
python tools/doctor.py
python skills/academic-video/scripts/pca.py --out work/pca --seed 42
~~~

打开 `work/pca/video/film.mp4` 查看二维预览。渲染需要本地中文字体，Linux 可安装 Noto Sans CJK，或用 `--font` 指向字体文件。所有示例都使用新输出目录，重复执行时换一个名字。

| 功能 | 依赖 |
|---|---|
| 故事、字幕、MP4 与样张 | Pillow、imageio-ffmpeg，通常可直接使用其附带的 FFmpeg |
| PDF 文本提取与数值计算 | pypdf、NumPy。扫描页需另行 OCR 和核对 |
| LaTeX 公式动画 | Manim Community、LaTeX、dvisvgm，系统需具备相应宏包 |
| Three.js 本地渲染 | Node.js 20+、npm、WebGL 2 浏览器、three、playwright-core |

### 复现上面的增强样片

先按[引擎指南](skills/academic-video/references/engines.md)准备 TeX 与浏览器。以下示例直接使用克隆目录。若从安装后的技能运行，请在该副本的 scripts/three 下准备依赖，或传入已安装依赖目录的绝对路径 `--three-dir`。技能安装器不会复制 node_modules。

~~~sh
python -m pip install "manim==0.20.1"
npm ci --prefix skills/academic-video/scripts/three --ignore-scripts --no-audit --no-fund
python skills/academic-video/scripts/pca.py --seed 42 --enhanced --final --out work/pca-hd
~~~

增强模式会生成公式片段、三维投影片段，再合成 1920×1080、30 fps 的 H.264 视频。省略 `--final` 可先渲染 960×540、12 fps 预览。需要换成自己的三列特征时，使用 `--data measurements.csv --columns x y z`。此示例仅中心化，未将每列缩放到单位方差。

## 用自己的材料

把资料放在项目工作目录，直接让 Codex 处理。无需自己填写 JSON。

~~~text
$academic-video 根据 paper.pdf、src/model.py、results.csv 做 90 秒中文科研讲解视频。
给懂线性代数但不了解本课题的学生看。先核对论文公式和代码里的归一化方向，
用一个数值例子演示关键步骤。用 CSV 对比同一测试集上的基线与改进方法，
最后给一个失败情形。模拟数据要标注，来源冲突不要自行选择。
交付 MP4、SRT、可编辑分镜、逐镜证据表与复现命令。
~~~

1. **定位材料。** 索引器按页或段落提取论文，静态解析 Python 函数与行号，记录 CSV 字段、缺失、异常、范围和文件哈希。不会自动运行用户的模型。
2. **编写分镜。** Codex 对照原文和实现，区分论文报告、输入数据重算、模拟与独立复现。选择要解释的机制和比较口径，编写计划，必要时制作定制动画。
3. **绑定数据。** 制作脚本检查引用位置，将 CSV 数据绑定到柱形或折线镜头和数字字幕。同一指标跨镜比较可固定纵轴。材料变化时可用原索引阻止误用旧计划。
4. **渲染验收。** 按帧生成画面和字幕，抽取每镜样张，完整解码检查帧数。文字、事实、数学和画面语义仍需逐项复核。

[论文与代码索引](skills/academic-video/references/evidence.md) · [数据绑定与示例计划](skills/academic-video/references/plan.md) · [题材与计算设计](skills/academic-video/references/animation.md) · [渲染参数](skills/academic-video/references/render.md)

### 无需私人材料的完整小实验

这个例子有[模拟方法说明](skills/academic-video/assets/example/note.md)、[模型函数](skills/academic-video/assets/example/model.py)、[结果表](skills/academic-video/assets/example/results.csv)和[已写好的计划](skills/academic-video/assets/example/plan.json)。进入学术技能目录后执行以下命令。

~~~sh
cd skills/academic-video
python scripts/intake.py --paper assets/example/note.md --code assets/example/model.py --data assets/example/results.csv --out work/index
python scripts/produce.py --paper assets/example/note.md --code assets/example/model.py --data assets/example/results.csv --index work/index/sources.json --plan assets/example/plan.json --out work/mae
~~~

核对 `work/mae/video/captions.srt` 中的 1.5 分钟和 1 分钟，再对照 `story.json` 和 `sources.json` 检查这两个数的来历。命令行可复用现成计划。换成新论文后需要 Codex 重新读材料、设计分镜，定位校验本身不能判断论文结论是否成立。

## 更多调用示例

~~~text
$humanities-video 以一张不能退的电影票为线索，解释沉没成本。
把“舍不得”留到最后再讲一次，给出一个值得继续留下的反例。
~~~

~~~text
$tech-explainer-video 用固定种子的蒙特卡洛实验讲圆周率。
用同一组样本展示 256、1024 和 4096 次结果，保留误差暂时增大的过程。
~~~

~~~text
$research-showcase-video 根据项目书、原型录屏和测试表做 45 秒挑战杯答辩开场。
给出对照、实际改善和一个失败样本，最后留一句话给现场讲者。
~~~

### 范围与复核

- 内置可执行场景包括 PCA、分步公式、随机撒点、电影票和模拟客流对比。Transformer、遗传算法、粒子群、时间序列等提供镜头与核对方法，需要按实际模型编写动作。支持自定义 MP4 片段。
- 默认横屏静音、画面内字幕，另附 SRT。可添加第二行翻译，使用 `--audio` 合成本地已授权混音。仓库不附音乐和字体。
- 输出目录包括成片、海报、每镜样张和解码报告。索引、点云和分镜可能包含未公开的研究内容，公开前只选取可分享的文件。
- 本仓库示例均为模拟或虚构。用 Windows、Python 3.13、Manim 0.20.1 和本地 Chrome 验证。运行 `python -m unittest discover -s tests -v` 检查资料解析、来源定位、CSV 绑定、PCA 几何、公式输入及视频解码。

制作方式借鉴了人文知识短片的前后呼应、科技科普的过程拆解，以及代码动画按帧渲染和预览核对的实践。四个技能各自携带渲染脚本，可以单独安装。
