# 白绮 106 中间肤色

按 104 和 105 的公共 sRGB 底色色样取中点，再量化到 8 位颜色。沿用 105 的肤色烘焙流程，以 104 双形态工程为输入，把向原 Live2D 色样移动的比例设为 45%。

| 版本 | 公共肤色底色 |
| --- | --- |
| 104 | 244、203、181 |
| 106 | 248、221、205 |
| 105 | 253、239、229 |

Unreal 同机位同灯光下，脱外套正面脸颊固定取样的受光 RGB 依次为 224、209、199，223、216、210，226、222、219。106 的亮度在两版之间，脸、颈和露出的手臂使用同一肤色基准。沿用 104 的闭口表情。

两形态 FBX 的顶点位置、面、UV 和材质区段逐项一致。103 张原生图中重烘焙身体、颈桥和五种面部状态的 7 张底色图，其余 96 张的哈希一致。每形态回归 33 组、197 姿态，新增标记为 0。Unreal 校验覆盖两套 348 骨网格、四种眼部切换、50 张常规图和 32 张嘴部图。Bifrost 回收 108 张仰头、抬臂与双刀动作图。当前为离线候选。

![104、106 和 105 的同机位肤色对照](../figures/baiqi_106_skin_midpoint/skin_104_106_105.jpg)

从 104 解包目录复现以下肤色。后续沿用 105 的导出和烘焙流程，使用 106 工程中生成的 `skin_palette.json`。

```powershell
$blender = 'C:/Program Files/Blender Foundation/Blender 5.3/blender.exe'
& $blender -b -t 4 --disable-autoexec --python-exit-code 1 --python scripts/recolor_baiqi_skin.py -- --source build/handover/BaiQi104/blender --source-inputs build/handover/BaiQi104/baked --out output/live2d_delta/baiqi_106_skin_midpoint --amount .45
```
