---
name: hardware-design
description: 多项目硬件设计总入口。从产品需求创建 KiCad 10 设计、继续现有电路、独立检查原理图和 PCB。支持功耗预算、选型、布线、装配和样机验证规划。按任务选择专项技能。
---

# 硬件设计

先判断目标。优先从工程、用户要求和数据手册找答案。只追问影响架构、成本、安全或尺寸且无法查到的输入。用户用自然语言表达需求，由你维护[项目配置](references/config.md)。逐条记录来源和可信状态。不得将举例中的数值带入实际板。

| 任务 | 做法 |
|---|---|
| 从零 | 用 hardware-requirements、hardware-architecture 整理边界，再用 power-design、component-selection 分配预算和选料。确认库和板框后按下方命令创建新项目，继续实现真实电路 |
| 继续 | 定位唯一正本和变体。continue 保存基准 XML、指纹和独立工作副本。在副本中实现授权变更，审核差异后按授权交付 |
| 只审查 | 用 review 读取当前设计，无需先初始化。按硬件风险调用专项检查，分列新增、历史、证据不足项 |

从本技能目录执行。命令参数均用绝对路径。已有目录不会被覆盖。需要 Python 3.10+、PyYAML 及 KiCad 10 CLI。

```bash
python3 -B scripts/run.py new "$new_project_dir" --size 80 60
python3 -B scripts/run.py init "$project"
python3 -B scripts/run.py continue "$project" "$work"
python3 -B scripts/run.py review "$project" "$out"
python3 -B scripts/run.py review "$work/design/$(basename "$project")" "$second_out" --baseline "$work/before.xml"
```

上表命令按目的选择。new 已生成配置，init 仅用于未配置的现有项目。尺寸单位 mm，未知时省略 --size。--demo 单独创建分压板示例。new 普通模式创建空白工程及可选矩形板框。不要把空白工程作为电路设计交付。

设计时阅读同级目录对应的 SKILL.md。先用 schematic-design 和 footprint-design 完成原生连接、器件属性和引脚映射。再依 pcb-layout-design 布局、布线和覆铜。开关电源、连接器、天线和高速通道分别选用 pcb-emc-review、pcb-rf-review 和 pcb-high-speed-review。需要时用 pcb-layout-preflight 比对几何。专项未独立安装时沿用本页要求和器件原厂规范，报告未覆盖项。

使用 hardware-design-review 核对 summary.json 和原始证据。返回 0 只表示完成筛查，2 或缺少摘要表示未完成。不要使用放宽规则、隐藏焊盘或排除新违规来清零。依 hardware-manufacturing 输出制造资料，按 hardware-bringup 记录样机测试。外部下单、上传设计及上电均要有对应授权。附带分析工具的来源见[清单](references/sources.md)。
