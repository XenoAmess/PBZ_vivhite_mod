# 白绮 108 后发色阶

104 的后发在正后方和斜后方看起来偏平，中央发束在底色图中接近同一色值。沿用原 Live2D 后发的两处主色样 `225, 234, 241` 与 `195, 211, 230`，给中部发束加上向发尾渐深的冷色过渡。比较强度 0.55 和 0.90 后采用 0.90。双形态同机位正后方的固定测区，平均 RGB 由 `225, 234, 242` 调整到 `215.96, 227.04, 237.38`。

导出检查中，双形态分别有 6,392 个后发面的 UV 发生变化，网格坐标、面索引和材质槽索引逐项一致。103 张原生贴图里只有后发底色图发生变化。正面唇周和背面头顶的固定取样区像素与 104 一致。肤色、唇线、后发透明度沿用 104。

每种形态复验 33 组动作、197 个姿态，记录与 104 一致，各包含 20 项 CC0 继承记录，新增标记为 0。Bifrost 回收 108 张屈伸、转头和原生双刀动作图。Unreal 5.7.4 读回两套 348 骨网格及四种眼部状态，完成常规回归与嘴部检查共 82 张，以及同机位受光图和底色图各 24 张。当前为离线候选。

![104 和 108 的正后方、斜后方与正面对照](../figures/baiqi_108_rear_hair/rear_hair_comparison.jpg)

从 104 的双形态工程与烘焙输入复现，再按交接手册导出和烘焙。

```powershell
$blender = 'C:/Program Files/Blender Foundation/Blender 5.3/blender.exe'
& $blender -b -t 4 --disable-autoexec --python-exit-code 1 --python scripts/refine_baiqi_rear_hair_pigment.py -- --source output/live2d_delta/baiqi_104_mouth_expression --source-inputs build/baiqi_104_mouth_surface_inputs --out output/live2d_delta/baiqi_108_rear_hair --strength .90
```
