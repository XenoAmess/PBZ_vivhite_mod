# 白绮舞蹈视频工作流

《极乐净土》动作验收与原生参考动作共用同一套验收入口。产出是穿脱外套的同机位姿态图和诊断回读。配乐艺术成片单独制作，舞台、构图、分辨率和音轨由成片请求决定。 [白绮模型动作验收](../qa/README.md#白绮模型动作验收)

## 4K 宇宙舞台艺术成片

第 235 轮穿外套重渲用第 240 轮候选清单校验 FBX 和对应发色配置，沿用深空舞台与 GARNiDELiA 原唱。Blender 按舞蹈重定向导出前景，成片为 3840×2160、30 fps 和 218.1 秒。 [235 穿外套正片](../output/baiqi_dance/gokuraku_jodo/BaiQi_235_Gokuraku_Jodo_DeepSpace_4K_CoatOn.mp4) [成片校验](../output/baiqi_dance/gokuraku_jodo/BaiQi_235_Gokuraku_Jodo_DeepSpace_4K_CoatOn.json)

深空独舞版使用第 217 轮通过离线复拍的脱外套 FBX、yurie 长版动作和用户指定的 GARNiDELiA 录音。节目长 3 分 38 秒，3840×2160、30 fps。白绮、实体圆台和接触阴影按 4K 像素密度在 Blender 渲染，再置入远景构图。片头和片尾使用疏星深空，片中经过旋涡星系、环形行星和暖色星云。人物和小圆台占画面的比例随时间缓慢变化，最后退入远景。画面由白绮、圆台和宇宙构成，音乐和动作署名写入文件元数据。原唱切入保持 2.90 秒。

完整成片和画面、音轨验证记录均已保存。 [观看 4K 正片](../output/baiqi_dance/gokuraku_jodo/BaiQi_217_Gokuraku_Jodo_DeepSpace_4K.mp4) [分辨率、帧数和音轨校验](../output/baiqi_dance/gokuraku_jodo/BaiQi_217_Gokuraku_Jodo_DeepSpace_4K.json)

前景分两个区间渲染。每帧写完会保存到前景缓存，两段结束后合成原唱和 4K 舞台图层。

```powershell
$review = 'artifacts/baiqi_171_turn_contact_review'
$job = "$review/dance_cosmic_217_4k"
$blender = 'C:/Program Files/Blender Foundation/Blender 5.3/blender.exe'
foreach ($span in @(@(0, 3271), @(3272, 6542))) {
    & $blender -b --python-exit-code 1 --python "$review/render_latest_baiqi_dance.py" -- `
        --variant baiqi_217_nape_blend_ramp --out $job --start $span[0] --end $span[1] `
        --width 3840 --height 2160 --samples 12 --cosmic-foreground `
        --camera-plan "$review/dance_video_212_720p/framing_plan.json"
    if ($LASTEXITCODE) { throw 'Foreground render failed' }
}
```

圆台前缘比脚底更靠近画面下方。用独立机位表补拍圆台容易出画的姿态，并保留完整前景缓存。

```powershell
py -3.13 scripts/run_baiqi_cosmic_dance.py platform-plan
& $blender -b --python-exit-code 1 --python "$review/render_latest_baiqi_dance.py" -- `
    --variant baiqi_217_nape_blend_ramp --out "$job/rim_reframing" --start 0 --end 6542 `
    --width 3840 --height 2160 --samples 12 --cosmic-foreground --camera-fixes-only `
    --camera-plan "$job/rim_reframing/plan.json"
```

四份深空底图保存在 `$job`，名称为 `quiet_ground_plate.png`、`nebula_ground_plate.png`、`orbit_ground_plate.png` 和 `light_ground_plate.png`。`stills` 用第 14、165、4320 和 6140 帧的前景展示各舞台。

```powershell
py -3.13 scripts/run_baiqi_cosmic_dance.py assets
py -3.13 scripts/run_baiqi_cosmic_dance.py stills
py -3.13 scripts/run_baiqi_cosmic_dance.py finish
```

### 穿外套版

穿外套版独立使用 `dance_cosmic_217_4k_coat_on` 缓存和 `--form coat_on`。四张深空底图、远景构图和原唱沿用脱外套版。先用本形态扫描 6,543 帧，再把圆台留边合并进本形态的机位表。前景投影为 3360×1890，在本片最大镜头中仍覆盖人物的实际像素尺寸。最终画布为 3840×2160。

穿外套版已完成全片解码和三处原唱同步回读。 [观看穿外套版 4K 正片](../output/baiqi_dance/gokuraku_jodo/BaiQi_217_Gokuraku_Jodo_DeepSpace_4K_CoatOn.mp4) [成片校验](../output/baiqi_dance/gokuraku_jodo/BaiQi_217_Gokuraku_Jodo_DeepSpace_4K_CoatOn.json)

```powershell
$coat = "$review/dance_cosmic_217_4k_coat_on"
& $blender -b --python-exit-code 1 --python "$review/render_latest_baiqi_dance.py" -- `
    --variant baiqi_217_nape_blend_ramp --form coat_on --out $coat --start 0 --end 6542 --scan
py -3.13 scripts/run_baiqi_cosmic_dance.py platform-plan --form coat_on
foreach ($span in @(@(0, 599), @(600, 3271), @(3272, 6542))) {
    & $blender -b --python-exit-code 1 --python "$review/render_latest_baiqi_dance.py" -- `
        --variant baiqi_217_nape_blend_ramp --form coat_on --out $coat --start $span[0] --end $span[1] `
        --width 3360 --height 1890 --samples 12 --cosmic-foreground --camera-plan "$coat/camera_plan.json"
    if ($LASTEXITCODE) { throw 'Coat-on foreground render failed' }
}
py -3.13 scripts/run_baiqi_cosmic_dance.py assets --form coat_on
py -3.13 scripts/run_baiqi_cosmic_dance.py finish --form coat_on
```

复现 235 时，扫描和前景渲染改用 `--model-selection "$review/baiqi_240_selection.json"` 选择 FBX 与发色，缓存目录设为 `$review/dance_cosmic_235_4k_coat_on`。将四张深空底图复制到该缓存。运行 `platform-plan` 时用 `--work` 指定该目录，运行 `assets` 和 `finish` 时传入同一 `--model-selection`，合成脚本会验证前景回执的模型哈希。

## 保留的常规舞蹈输出

在项目根目录运行以下命令。需要 Python 3.11 或更新版本、Blender 5.3 和 FFmpeg。默认使用 yurie 长版。脚本从本地 ZIP 读取 VMD，把骨骼动作重定向到白绮，在 Blender 里逐帧渲染，再用 FFmpeg 输出 720p、30 fps 的 H.264 MP4。

```powershell
py -3 scripts/run_baiqi_dance_video.py
```

| 动作 | 项目内原包 | VMD 范围 | 输出 |
| --- | --- | --- | --- |
| おんぞ | `resources/third_party/gokuraku_jodo/onzo-gokuraku-jodo.zip` | 0–643 | `BaiQi_Gokuraku_Jodo_onzo.mp4` |
| yurie | `resources/third_party/gokuraku_jodo/yurie-gokuraku-jodo.zip` | 0–6542 | `BaiQi_Gokuraku_Jodo_yurie.mp4` |

两份 MP4 和各自的 JSON 报告保存在 `output/baiqi_dance/gokuraku_jodo/`。报告记录模型与 VMD 哈希、截取范围、分辨率、脚部 IK 诊断、未映射轨和署名。渲染中断后可用相同命令继续。脚本会按模型、动作、渲染代码和画面参数区分缓存，并复用写完的 PNG。

默认模型是 `output/live2d_delta/baiqi_121_coat_layers/BaiQi_CC0_coat_off.blend`，它保留了白绮 104 的肤色和嘴部造型。可以用 `--model` 指定同一白绮骨架的其他 Blender 版本或有外套版本。视频按 Blender 源模型的服装权重变形，游戏引擎内的布料模拟需要在游戏端单独验收。

默认 `--color-profile reference104` 在渲染进程里校正曝光和可见皮肤材质，同时单独处理虹膜、眼线与发丝的对比。它使用源模型已有的眼部保护分支，以及几何节点实际分配给身体的皮肤材质。要复查最初的舞台色彩，用 `--color-profile original`。两套设置自动使用各自的缓存。
肤色、眼睛、发丝和编码回读的检查顺序见 [白绮肤色与渲染一致性](BaiQi_Color_Rendering.md)。

长版已纳入[白绮模型动作验收集](../qa/README.md#白绮模型动作验收)。在同一对白绮 Blender 模型上，验收脚本从 0–6542 帧采样，检查两种外套形态的相同动作和机位。短版作为可选的重定向对照。

调整动作或机位时，可以先渲染一小段。用 `--motion` 选择一套动作，`--start` 和 `--end` 按 30 Hz VMD 帧编号取区间，`--output` 可把试片放到独立目录。

```powershell
py -3 scripts/run_baiqi_dance_video.py --motion yurie --start 1704 --end 1883 --output artifacts/baiqi_dance_preview
```

长版默认使用用户指定的 BV1us41137Fd 视频音轨。源 MKV 的 AAC 音轨已无损提取到 `resources/third_party/gokuraku_jodo/yurie-bv1us41137fd.m4a`。逐段对照原视频舞者的腕、膝和脚步，长版从源音频的 2.90 秒开始合成。脚本显式按 BT.709 矩阵和视频范围编码，并在文件里写入对应色彩标记。

两个动作包都只有动作数据。使用 `--audio` 可以换音源，也可以用 `--silent` 生成静音版。已渲染的画面可以通过 `--encode-only` 直接合成音轨，画面参数须与初次运行一致。

```powershell
py -3 scripts/run_baiqi_dance_video.py --encode-only
```

yurie 版使用其他音源时默认从音频起点开始。おんぞ版的默认切入点是 56.8 秒，来自两套 VMD 躯干、手臂和脚步的时间对照。录音版本或留白不同时，用 `--yurie-audio-start` 或 `--onzo-audio-start` 按秒校正。如果你已有裁好的短版音轨，可直接用 `--motion onzo --onzo-audio 文件 --onzo-audio-start 0`。

项目内也保存了 Chiloven945 公开发布的 Note Block 编曲及其合成 FLAC，可用于本地试听。以下命令在现有缓存上生成带 `_instrumental` 后缀的 MP4 和报告。这个伴奏的署名和许可会写入文件元数据。 [编曲发布](https://noteblock.world/song/zKjP2Xuie2) · [CC BY-SA 4.0](https://creativecommons.org/licenses/by-sa/4.0/)

```powershell
py -3 scripts/run_baiqi_dance_video.py --encode-only --output-tag instrumental `
  --audio 'resources/third_party/gokuraku_jodo/chiloven945-gokuraku-jodo-synth.flac' `
  --audio-credit 'Chiloven945 (NBS arrangement, CC BY-SA 4.0) https://noteblock.world/song/zKjP2Xuie2'
```

工作流映射白绮的躯干、四肢、手指和脚部 IK。yurie 选用包内适配较长 `上半身2` 的 VMD。原动作模型专有的头发、裙摆、道具和表情轨未绑定到白绮。

两个原包保留在项目的 Git 忽略目录，包内原有说明和 VMD 随原包保存。yurie 允许修改动作，请保存署名，其说明禁止再分发动作和商业使用。おんぞ参考了のあん的翻跳。原曲为 GARNiDELiA 的《極楽浄土》，みうめ为原舞蹈编舞。 [yurie 动作说明](https://www.nicovideo.jp/watch/sm29180863) · [おんぞ动作原包](https://bowlroll.net/file/343534) · [のあん舞蹈参考](https://www.youtube.com/shorts/oNjBYuBSuZA) · [原曲](https://www.nicovideo.jp/watch/sm28709142)
