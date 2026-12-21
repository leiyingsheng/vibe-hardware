---
name: pcb-layout-preflight
description: 检查安装干涉、线宽突变、离群焊盘和多余绕线。
---

# PCB 几何复核

1. 按实际安装尺寸给出双面禁放半径，分别查孔是否存在、庭院侵入、本体限高和工具包络。无庭院时标为未覆盖。

2. 以层、网络和坐标定位每个变宽点，区分负载主干和采样支路。短线简化先核障碍、端点、回流和调长。检查导入工程中偏离封装的焊盘及钢网。

3. 用 hardware-design 的 review 获取 audit.json，逐项比较 mounts、pad_outliers、width_steps、bends、shortcuts 和 unresolved。未配置时用原生几何测量补证。
