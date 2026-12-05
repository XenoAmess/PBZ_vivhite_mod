# 白绮 105 原设肤色对照

以 `resources/Delta.zip` 的原始 Live2D 默认设定为参照。在仓库保存的 [默认渲染](../../repro/baiqi_source/default.png) 取下半张脸的平涂色，主色为 sRGB 254、243、234。104 的脸、颈桥和上臂共用 244、203、181 的基准，受光时会显得偏暖棕。

用同一相机和灯光对照向原设移动 70% 和 90% 两档。选用 90%，公共底色为 253、239、229。身体色图沿单调曲线提亮，脸部通过原眼部保护遮罩使用相同色样，颈桥仍保留从上端到底部的过渡。换主光和斜视复查两套外套形态，脸、颈、手臂和手使用同一套白皙暖色，面颊和颈根还有明暗。沿用 104 的闭口表情，Unreal 正面底色图的唇线宽度仍为 103 像素。

103 张原生贴图中更新 7 张底色图，分别对应身体、补颈和五种面部状态。其余 96 张原生图逐张哈希一致。原面部画稿、眼部遮罩、五种状态里被充分覆盖的眼部像素和身体贴图的 alpha 均通过对照。两份 FBX 的顶点位置、面、UV 和材质区段逐项一致。

Unreal 5.7.4 读回两套 348 骨网格和四种眼部切换。两档预览 48 张，选中候选另有 50 张常规回归和 32 张嘴部图。每形态 33 组、197 姿态数值与 104 一致，保留 20 项 CC0 继承记录，新增标记 0。通过 Bifrost 回收 108 张仰头、抬臂及双刀攻击的双形态局部和全身图。当前为离线候选。

![与原 Live2D 白绮及 104 的同机位对照](../figures/baiqi_105_fair_skin/skin_live2d_comparison.jpg)

![双形态脸、颈及手臂的受光对照](../figures/baiqi_105_fair_skin/skin_face_neck_arms.jpg)

从 104 解包目录生成 105。导出和烘焙沿用交接手册的参数。原生材质输入使用新工程目录里的 `skin_palette.json` 作为肤色样本。

```powershell
$blender = 'C:/Program Files/Blender Foundation/Blender 5.3/blender.exe'
& $blender -b -t 4 --disable-autoexec --python-exit-code 1 --python scripts/recolor_baiqi_skin.py -- --source build/handover/BaiQi104/blender --source-inputs build/handover/BaiQi104/baked --out output/live2d_delta/baiqi_105_fair_skin --amount .90
```
