# 独立渲染器

在隔离的 Python 3.11+ 环境安装 Pillow 和 imageio-ffmpeg。每个技能可独立使用本地脚本，命令以技能目录为基准。工作文件放到用户项目目录。默认尝试系统中文字体，Linux 可安装 Noto CJK，或用 --font 指定可用字体文件。系统自动选择不保证字形或授权，检查最终画面和发布范围。

~~~sh
python -m pip install "Pillow>=10.1" "imageio-ffmpeg>=0.5"
python scripts/render.py work/story.json --preview --out work/preview
python scripts/render.py work/story.json --out work/final
~~~

输入 UTF-8 JSON。每镜 title、caption、kind 和 duration 必需。title 建议 13 个汉字以内，caption 建议 26 个字以内，subtitle 可加单行翻译。时长单位秒，0.5 至 600。长句拆镜，无法容纳的文字会报错。

~~~json
{
  "title":"路线预测 · 模拟",
  "theme":"academic",
  "scenes":[
    {"kind":"bars","duration":5,"title":"平均偏差有多大？","eyebrow":"ERROR",
     "caption":"候选方案的平均绝对误差小半分钟。","unit":"平均绝对误差（分钟）",
     "values":[1.5,1.0],"labels":["参照方法","候选方法"],"highlight":1}
  ]
}
~~~

| 字段或类型 | 含义 |
|---|---|
| theme | paper 纸色、tech 深蓝、academic 青绿、showcase 浅色 |
| steps | labels 传入 2–4 个短标签，依次点亮 |
| range | bars 或 line 可用 [下界,上界] 固定纵轴，必须包含零与全部值。同口径跨镜比较时共用范围，例如 [0,100] |
| bars | 2–4 个有限数值，标签等长，保留零基线。highlight 用从 0 开始的序号 |
| line | 至少两个有限数，横轴等间距，labels 为首尾两端。按原始次序逐点揭开 |
| orbit、network | 抽象图形，适合引入或转折。不能作为真实机制或实验图 |
| projection | pairs 每行是原坐标和投影坐标共四个数，均处于 [-1,1]，供内部 PCA 示例 |
| clip | file 为故事目录下相对路径的本地 MP4。镜头长度不超过片段。保留比例，嵌入中心区域，忽略原音轨 |
| source | 内部核对用位置或数组，写入报告，不显示在画面上 |

预览为 960×540、12 fps，正片为 1920×1080、30 fps，逐镜就近取整到帧。使用新目录。输出 film.mp4、captions.srt、poster.png、每镜 shot 图片和 report.json。全片解码复核总帧数，记录文件哈希。仍须看实际画面检查字形、数据和转场。字幕文件是时间轴文本，画面已烧录字幕。

需要音频时通过 --audio 指定用户提供或允许使用的本地混音文件。时长超出会被裁到片尾，短缺部分补静音。预先核对节奏与原稿。若要多个音轨、纵向构图、复杂曲线或场景间连续运镜，在工作目录中改写镜头或合成逻辑并重新测试。
