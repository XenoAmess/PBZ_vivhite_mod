# 白绮 129 持武器时的裙摆回落

128 的外套局部修正解决了极限抬腿侧面露裙。实机继续跑切装和持武器待机时，发现裙片可能在动作结束后卡在外套外。一次手动重置能让裙片在相同姿势落下，验证了问题与布料状态有关。

129 将原生 Chaos 布料的动画驱动刚度设为 0.60、阻尼设为 0.12。穿脱外套均使用同一组回弹参数，仍采用 128 的两套几何、骨骼、布料绑定和 160 张贴图。0.54 正式包在同一动作后还留下细小白点，0.56 的实机同场景通过，极限停留的两个机位各出现 2 像素新露边。0.60 的极限停留和回落通过，0.62 又在斜视机位复现露边。

Steam 实机版本 26367565 运行了最终烘焙包。脱外套出招三次，穿外套后跑步，停在持武器待机。原复现区域在停步和两分钟后都没有再出现白斑。随后穿外套连续六次转向出招，录像每半秒检查一次，共 26 张，另复看操作后的侧面机位。实机原安装的九个容器和原存档的 27 个文件经哈希核对。 [持武器时的回落对照](../figures/baiqi_129_combat_skirt_recovery/combat_recovery.jpg) [连续转向出招](../figures/baiqi_129_combat_skirt_recovery/combat_direction_changes.jpg) [穿脱外套](../figures/baiqi_129_combat_skirt_recovery/runtime_wardrobe.jpg)

129 继续沿用 104 的脸部底色和略厚上挑的闭口表情。实机包内脸、颈和身体的材质绑定读回通过；脸部底色与已装 103 逐像素相同。同一存档和机位下，场景光照稳定后，脸颊 RGB 中位数从基准 103 的 `[220,178,161]` 到 129 的 `[224,184.5,168]`。进场偏暗的采样里，人物和背景整体一起变暗。 [实机肤色](../figures/baiqi_129_combat_skirt_recovery/runtime_skin.jpg) [实机读回和采样数据](../figures/baiqi_129_combat_skirt_recovery/runtime_verification.json)

30、60 和 120 Hz 的双形态共 168 个几何采样，其中 60 个极限停留和回落采样与皮肤及长袜的相交计数为 0。原 127 极限抬腿另一侧的 10 像素露边在 129 为 0。290 个穿外套衣片机位中，极限停留、回落与压力组没有新增露边，常规和加密组各有局部单像素边缘变化，合计三张。82 张脸部、眼部和嘴型渲染与 128 逐像素相同。 [极限侧面同机位](../figures/baiqi_129_combat_skirt_recovery/side_clearance.jpg) [离线回归数据](../figures/baiqi_129_combat_skirt_recovery/production_verification.json)

同一烘焙包在另一套独立实机目录复验了游戏内限帧，12 次帧间隔采样的中位数折算为 30.00 FPS。同样的切装、出招和跑步结束后，裙摆回落，在持武器待机两分钟后原复现区域也没有露裙或白点。 [30 FPS 实机对照](../figures/baiqi_129_combat_skirt_recovery/runtime_30_fps.jpg)
