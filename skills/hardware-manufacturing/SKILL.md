---
name: hardware-manufacturing
description: 生成并复核 BOM、Gerber、钻孔、坐标和装配资料。
---

# 制造交付

1. 锁定板版本、装配变体、层序、表面处理和工厂能力。按 KiCad CLI 帮助导出 gerbers、drill、pos 和 sch export bom 到新目录。

2. 用独立查看器逐层对齐板框、槽、PTH/NPTH、阻焊桥、钢网和丝印。按位号核 BOM 与贴装清单的 DNP、数量、底面镜像、原点和极性。

3. 输出版本、文件清单、哈希及待确认工艺。不得默认上传或下单。CAM 修改后逐层复核差异。
