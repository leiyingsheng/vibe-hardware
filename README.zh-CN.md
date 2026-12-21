# Vibe Hardware

**随心造硬件** · 用自然语言描述需求，用 KiCad 设计和检查电路板。

[English](README.md) · [总入口](skills/hardware-design/SKILL.md) · [配置说明](skills/hardware-design/references/config.md) · [第三方许可](skills/hardware-design/references/sources.md)

适用于 KiCad 10。一个总入口和 14 个专项技能覆盖需求、架构、电源、选型、原理图、封装、布局、几何、EMC、RF、高速、联合审核、制造、样机调试。专项提供设计和复核方法。可执行程序负责工程创建、准备增量工作副本及自动检查。复杂电路需要结合原厂资料和具体设计工作完成。

## 安装和试用

解压后把 skills 下需要的目录复制到 ~/.codex/skills/。保留已有同名目录，先比较差异。总入口包含所需分析脚本。使用 Python 3.10+、PyYAML 6 和 PATH 中的 kicad-cli 10。可用自然语言调用，例如「$hardware-design 从零设计一块电池电压检测板，先给出输入范围、误差和静态功耗预算」。

在本仓库根目录选择新的工作目录，运行示例。

```bash
python3 -m pip install -r requirements.txt
tool=skills/hardware-design/scripts/run.py
python3 -B "$tool" new ./Sample --demo
python3 -B "$tool" review ./Sample/Sample.kicad_pro ./first
python3 -B "$tool" continue ./Sample/Sample.kicad_pro ./work
python3 -B "$tool" review ./work/design/Sample.kicad_pro ./second --baseline ./work/before.xml
PYTHONPATH=skills/hardware-design/scripts python3 -B -m unittest discover -s tests -v
```

| 命令 | 输入与结果 |
|---|---|
| new | 指定新目录，按目录名建空白原理图、双层 PCB 和配置。--size 80 60 给出矩形板框 mm。--demo 另建自带符号和封装的双电阻分压示例，空载输出约为输入一半 |
| init | 读取现有项目的图页、层及制造规则，在项目内建立配置草案。已有文件拒绝覆盖 |
| continue | 生成 design 副本、输入指纹及 before.xml。先验证库完整，授权编辑后用旧网表复核实际变化 |
| review | 对已绘制的项目执行 ERC、DRC、一致性、几何、装配、连线与 EMC 分析。无配置也能用，缺少约束会记录在 unchecked |

结果以 summary.json 和原始证据为准。0 表示完成分析，2 表示未完成。缺少摘要、无效配置、空板、同名子页或工程外引用需先处理。入口仅支持已保存的同名主图和板文件，复杂层次和第三方库需核实。读取几何时使用已保存的铜区。通用布局默认间距和 EMC 预筛仅供核查，投板前另做器件、制造和实测验证。报告及实际项目配置可能包含商业设计信息。

## 使用边界

分压板用于演练项目工具，探针是裸铜接触点，未定义负载、电压额定值或制造公差。示例和模板不得作为产品规格。选型、自动生成任意功能电路、交互布局、实物调试和生产下单不由命令行自动完成。MIT 授权见 LICENSE，第三方脚本分别保留原许可证。
