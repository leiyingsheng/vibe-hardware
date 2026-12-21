# 依赖清单

仅随附使用到的脚本及其依赖。各上游保留在 scripts/vendor 下独立目录，均附 MIT 许可证与版权声明。升级时从对应仓库取同版依赖，避免混用运行环境中的同名技能。

| 子目录 | 锁定源码 | 使用范围 |
|---|---|---|
| happy | [aklofas/kicad-happy](https://github.com/aklofas/kicad-happy/tree/84dd153ff6bb4f9489d8d2d1876bdc94b338bda1) | KiCad 原理图、PCB、EMC 与解析依赖 |
| john | [John-owo/pcb-agent-workflow](https://github.com/John-owo/pcb-agent-workflow/tree/357cff4bc95b5908caa175f6fc0efcf51f7719c5) | 比较 XML、核对引脚和焊盘 |
| keitark | [Keitark/pcba-design-skills](https://github.com/Keitark/pcba-design-skills/tree/d41e9996f052016727403236cf0f7476f8f23a1b) | 独立验证连接分组及网表结构 |
| studio | [studio-edul/pcb-layout-skill](https://github.com/studio-edul/pcb-layout-skill/tree/62921624db3dffdb0afa097f6b270f68acde3c4d) | 导入器、外框间距与双面禁放区。导入器标注 KiCad 6–9，当前 KiCad 10 板另对照原生结果 |
| hminhphi | [hminhphi/kicad-pcb-workflow](https://github.com/hminhphi/kicad-pcb-workflow/tree/7d457ccd2f8246f9cb9e9ef71db79e9de0bae45d) | 仅用于本地封装库尺寸提取。双层直流求解器不适用于这块四层板 |

