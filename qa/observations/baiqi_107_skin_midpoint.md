# 白绮 107 中间肤色

取 104 与 106 的公共 sRGB 肤色中点。脸、颈和身体共用这个基准。沿用 104 的闭口表情与 105 的烘焙流程。

| 版本 | 公共肤色底色 |
| --- | --- |
| 104 | 244、203、181 |
| 107 | 246、212、193 |
| 106 | 248、221、205 |

同机位对照覆盖正面、斜视和上半身，包含穿外套与脱外套两种形态。107 的脸颊亮度在 104 与 106 之间。原生贴图中重烘焙身体、补颈和五种面部状态的 7 张底色。两份 FBX 逐项核对顶点位置、面、UV 和材质区段。

每形态离线回归 33 组、197 姿态，新增标记 0。Unreal 读回两套 348 骨网格及四种眼部切换。Bifrost 回收仰头、抬臂及双刀动作的 108 张图。当前为离线候选。

![104、107 和 106 的同机位肤色对照](../figures/baiqi_107_skin_midpoint/skin_104_107_106.jpg)

```powershell
$blender = 'C:/Program Files/Blender Foundation/Blender 5.3/blender.exe'
& $blender -b -t 4 --disable-autoexec --python-exit-code 1 --python scripts/recolor_baiqi_skin.py -- --source build/handover/BaiQi104/blender --source-inputs build/handover/BaiQi104/baked --out output/live2d_delta/baiqi_107_skin_midpoint --amount .225
```
