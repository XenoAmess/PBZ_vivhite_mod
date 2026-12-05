# 白绮 104 闭口表情

在 103 的闭口曲面上保留 Live2D 默认 `Mouth2` 唇线。正面画面右侧嘴角微抬，嘴幅稍宽，唇线略厚，整脸能读到一点挑衅感。闭口曲面与原画唇线一起移动，两种外套形态使用同一个头部。

先比较三档嘴角抬升，再比较两档嘴幅和线宽。采用原图坐标抬升 3.1 像素、嘴幅增加 11%、唇缝附近纵向展开 26% 的参数。UE 正面底色图用固定区域和亮度阈值测得唇线宽度由 92 增至 103 像素，平均线宽由 3.92 增至 4.88 像素，画面右侧嘴角相对左侧的高度差由 2 增至 6 像素。

第一次放宽时，嘴角外出现一小道受光折痕。将过渡收进唇周，并让顶点沿拟合的邻近面颊曲面移动。脱外套正面同机位测区内，折痕最暗处与 103 的亮度差由 30.94 降至 5.79。双形态各有 804 个顶点移动，最大位移 2.53 毫米，与原口腔内层的相交数为 0。FBX 各有 1,695 个面的顶点位置变化，面索引、材质和 UV 逐项一致。103 张原生贴图的 SHA-256 与 103 相同。

Unreal 5.7.4 读回两套 348 骨网格、四种眼部切换和穿外套形态的四个外套槽。常规回归 50 张，嘴部预设 32 张。正面、换灯、侧面和约 20° 至 42° 仰视的对照继续显示一条闭口唇线。Blender 每形态回归 33 组、197 个姿态，保留原基模的 20 项记录，新增标记 0。通过 Bifrost 回收 72 张仰头、双刀出招的双形态动作图。当前为离线候选。

![Unreal 正面整脸与嘴部放大](../figures/baiqi_104_mouth_expression/mouth_front_comparison.jpg)

![两种外套形态的正面与仰视对照](../figures/baiqi_104_mouth_expression/mouth_low_angle_comparison.jpg)

从 103 解包目录生成双形态工程，可继续沿用交接手册的导出参数。

```powershell
$blender = 'C:/Program Files/Blender Foundation/Blender 5.3/blender.exe'
& $blender -b -t 4 --disable-autoexec --python-exit-code 1 --python scripts/refine_baiqi_mouth_expression.py -- --archive build/handover/BaiQi103 --out output/live2d_delta/baiqi_104_mouth_expression --lift 3.1 --width-growth .11 --line-thickening .26
```
