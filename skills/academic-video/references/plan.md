# 由材料制作有引用的故事

Codex 负责从正文判断问题、方法、结论和局限，脚本负责定位、校验、绑定、编码。先运行 intake.py，再查看 sources.json。示例包含[方法说明](../assets/example/note.md)、[模型源码](../assets/example/model.py)、[实验表](../assets/example/results.csv)和[计划](../assets/example/plan.json)。可从本技能目录直接运行以下命令。

~~~sh
python scripts/intake.py --paper assets/example/note.md --code assets/example/model.py --data assets/example/results.csv --out work/index
python scripts/produce.py --paper assets/example/note.md --code assets/example/model.py --data assets/example/results.csv --plan assets/example/plan.json --index work/index/sources.json --out work/example
~~~

每个镜头沿用[通用协议](render.md)，另外使用以下字段。

| 字段 | 用法 |
|---|---|
| refs | 引用数组。从 sources.json 的 segments 或 symbols 复制精确的 ref，例如 ["P1:p4","C1:L4-L7"]。手写台词需逐句核对原文。 |
| bind | 柱形或折线镜头读取整张 CSV。指定 id、value 数值列和 label 唯一标识列。须写 unit，省略 values 和 labels。 |
| caption | 有绑定时可写 {first}、{last}、{delta}，分别取首值、末值和末减首。自动格式化为六位有效数字，不能把差值直接当百分比。 |
| file | clip 素材放在计划所在目录或其子目录内，使用相对路径。 |
| source | 编译后生成，随镜头进入 story.json 和 video/report.json。 |

每镜需要 refs 或 bind。一个绑定对应一个数据集。按 CSV 记录顺序绘制，不自动排序、平均、删除离群点或推断量纲。折线仅用于等间距序列，横轴显示首尾标签。比较 2–4 组用柱形。连续比较同一指标时给各镜填写相同的 range，例如 [0,3]。对重复实验先保留分组、样本量与误差定义，用独立脚本汇总。非等间距、误差带、对数曲线和多条曲线请用定制片段。

--index 比对索引，发现变化即中止。修订论文或替换数据后先更新分镜与索引。脚本校验来源定位是否存在，不判断引用是否支持台词。程序默认渲染 540p 预览，加 --final 输出 1080p。每次选择新的 --out。故事和来源记录在输出根目录，成片在 video 子目录。

**复核示例**　四次观测的两组绝对误差分别为 (2,0,3,1) 和 (1,1,1,1)，均值 1.5 与 1.0，单位分钟。该比较只适用于示例的四次模拟。替换示例时同步检查标题和时间范围，避免只改数字。
