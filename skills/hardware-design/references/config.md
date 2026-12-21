# 每个项目一份约束

从所选 .kicad_pro 的父目录读取 资料/设计规则/hardware-design.yaml，不向上查找。新工程和 init 会生成草案，已有文件不会覆盖。空缺的专项在摘要 unchecked 中说明。多装配版本使用对应副本和当前导出网表，variant 只标识装配方案，不会切换 KiCad 变体。

| 字段 | 用法 |
|---|---|
| version、project | 版本 1，项目文件名去除 .kicad_pro。改名后重新核对约束 |
| requirements | 每条写 item、source、status。记录用户输入、资料版次和页码、计算假设、确认状态。文本需求由审查人核对，需自动检验的约束另填下方字段 |
| observed | 初始化时采集的层、图页、封装数量和工程规则。以最新 observed.json 为准 |
| pcb.required、pcb.nets、pcb.ground | 必需位号、关注网名和回流地网。填写 KiCad 完整网名，含层级前缀 |
| pcb.holes | 每条为 [中心 X, 中心 Y, 圆形铣边半径, 双面禁放半径]，均为 KiCad 原始坐标 mm。其他孔型另核 |
| pcb.ports、pcb.watch、apart | 端口与受关注器件两两量测。apart 每条为 [位号, 位号, 最小外框间距 mm]，按跨面投影 |
| pcb.pad_box、pcb.bypass | 位号到局部坐标绝对值上限的映射。旁路项用 [电源网, IC 位号, 电容位号] |
| pcb.reference、pcb.sample_mm | 信号层到参考铜层的映射及正采样步距。按实际叠层设置，缺失的层不能算连续 |
| pcb.pairs | 每个差分对包含两组 [网络, 起点位号.脚号, 终点位号.脚号]。中心线长度不含过孔垂直段 |
| schematic.sheets | 图页文件名映射到分组。每组至少两个唯一的位号.脚号。按原生导线及 XML 双重核查 |
| schematic.assembly | one_of 每组恰装一个。fitted 和 dnp 分别列必装与不装位号。values 是位号到原始标称字符串的映射 |

报告含完整设计信息。外发技能时排除项目配置、报告、日志和设计资料。通用评估采用当前板的实际制造规则，开源布局器的默认值只作为参考。
