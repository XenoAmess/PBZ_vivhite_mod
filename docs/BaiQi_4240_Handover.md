# 白绮 4240 发行与交接

> Windows 玩家请使用 [4240.1 外观与伊芙语音整合包](https://github.com/XenoAmess/PBZ_vivhite_mod/releases/tag/baiqi-mod-4240.1)。下文的 4240 原版在 Steam 构建 26936481 读档进关时会崩溃。新版的安装、语音授权来源和验证结果见[使用说明](BaiQi_4240_Eve.md)与[实机验收](BaiQi_4240_Eve_QA.md)。

2026 年 12 月 22 日，4240.1 已在 [Nexus Mods 第 2104 号页面](https://www.nexusmods.com/phantombladezero/mods/2104)发布。后续更新沿用该页面。[文件页](https://www.nexusmods.com/phantombladezero/mods/2104?tab=files)提供手动下载，发布时核对了包内 15 项文件。站内依赖搜索在发布时返回错误，未能设置下载前的依赖提示。请先按正文链接安装 [PBZ - Outfit Framework](https://www.nexusmods.com/phantombladezero/mods/903) 和 [PBZModLoader](https://www.nexusmods.com/phantombladezero/mods/113)。伊芙战斗语音已内置。

4240 是可编辑模型版本。模型保留白发、紫色虹膜、镜框和深蓝金边衣装。领口、攀梯前襟、侧腰内衬、面颊及穿外套唐式格挡的裙片已完成本版离线复验。下文保留 4240 初版交接记录。

## 下载与安装

| 附件 | 用途 |
| --- | --- |
| `BaiQi_4240_Windows_Mod.zip` | 外观槽 7351、白绮外观容器三件套、原生皮肤补偿及其脚本。 [Windows 下载](https://github.com/XenoAmess/PBZ_vivhite_mod/releases/tag/baiqi-mod-4240) |
| `BaiQi_4240_Model_Archive.zip` | 穿外套与脱外套两套 Blender 和 GLB 网格，附材质、贴图和导入回读。 [模型下载](https://github.com/XenoAmess/PBZ_vivhite_mod/releases/tag/baiqi-model-4240) |

| 附件 | SHA-256 |
| --- | --- |
| Windows Mod | `89e94b4ce3a8c8128cf521dc7c88b22731f37951e6eb3e400e066f5cc1bd701d` |
| 3D 模型 | `7a0c337031aeaf6eacefc174e51536ebc2ab6f67b775b0ad0e94d371d75b6f5d` |

1. 准备 Windows Steam 版《影之刃零》、PBZ Outfit Framework 与 PBZModLoader。外观框架提供衣装槽 7351。伊芙战斗语音单独管理。 [框架及 054 历史安装说明](../qa/releases/baiqi_054_standalone.md) [语音适配说明](../qa/releases/baiqi_054_eve.md)
2. 退出游戏，把同一外观槽先前的白绮外观 `.pak`、`.utoc`、`.ucas` 一起移到游戏加载目录外备份。将新版压缩包内的 `ProjectPBZ/` 合并到游戏根目录。压缩包的 `manifest.json` 给出每个文件的 SHA-256。
3. 确认 PBZModLoader 的 `baiqi-native-skin` 启用。下次启动游戏后，在「角色 → 外观」选择「白绮」。右侧开关控制外套。
4. 回退时先退出游戏，按安装清单撤下 4240 的外观三件套。若原安装没有共用皮肤补偿，同时撤下本次新增的皮肤补偿三件套和 `baiqi-native-skin/main.js`。把先前备份的白绮外观三件套一并还原。

原候选的 Steam 参考构建为 `26367565`。本地 `26936481` 已完成 4240 的文件安装及七项哈希复核，游戏内加载、关卡画面与帧时待实机确认。

## 模型与维护

Blender 资产中的可见网格可按材质槽编辑。GLB 用于外部引擎导入，贴图随文件打包。模型附件保存中立姿势几何、UV 和便携材质。骨骼绑定、动作图、Chaos 布料及姿态驱动修形在 Windows Mod 与原版游戏的组合中生效。

调整造型时同时检查穿外套和脱外套两套形态。第 40–43 槽控制可移除外套。第 23 槽包含裙片，唐式格挡的动作峰值使用第 19 路姿态驱动。人体自身穿模优先修复。人物与武器间的穿模可按项目验收规则接受。 [动作验收规则](../qa/README.md#白绮模型动作验收)

制作所用模型检查点、Mod 包和模型包的依赖关系通过两个附件各自的 `manifest.json` 留档。`scripts/ue_export_baiqi_release_mesh.py` 从经哈希确认的 UE 工程导出可见网格及白绮贴图。`scripts/build_baiqi_release_model.py` 将导出结果转换为两种形态。`scripts/package_baiqi_public_release.py` 校验候选并生成两个公开附件。经缓存复拍的验证图和阶段报告保存在本机验收工作区。

本次模型附件从经哈希校验的 Windows 容器导出。穿外套有 26 个可见分区及 100,535 个三角面，脱外套有 22 个分区及 93,211 个三角面。每个可见分区均有打包底色贴图。两份 Blender 文件已重新打开，GLB 已核对三角面数和内嵌贴图。Unreal 独立回读与 Windows 容器的可见分区、材质名和逐分区三角面数一致。

重建本次模型包时，用 `export_baiqi_cooked_release_mesh.py --stage … --runtime … --out …` 读取该检查点的 `runtime_stage.json` 和已签出 Windows 容器目录。中间目录里的 `private-readback/` 供本机排查。也可从对应 UE 工程启动 Python commandlet，设置 `PBZ_BAIQI_RELEASE_STAGE` 和 `PBZ_BAIQI_RELEASE_MESH_OUT` 后用 Unreal 导出器复核。Blender 后台执行 `build_baiqi_release_model.py`，在 `--` 后传入 `--source` 中间目录和 `--out` 交付目录。

## 已验收和待检项

- 4240 通过 81 个几何姿势、14,036 条动作样本，以及工作室光和西谷参考光各 12 个配对姿态与对应的冷重载复拍。
- 唐式格挡在 60 Hz 和 240 Hz 的目标帧分别盖回 4 个和 2 个露肤取样点，保留原有修复。裙边仍有少量残余自穿模。
- Windows 候选归档通过 580 个挂载资源和 1,080 个归档成员校验。本机安装用的七个运行文件与公开 Mod 附件一致。
- 第 1200 轮的隔离实机进入西谷并加载白绮，采集阶段退出。第 1220 轮集中实机在完成该批 20 次合格迭代后执行。4240 是其中第 7 次。关卡画面、帧时和持续运行稳定性需要现场复核。

## 入库范围

Git 保存制作与验收源码、动作索引和配置、精简后的发行记录和代表性对照图。可下载的模型和 Mod 文件通过 Release 交付。中间构建、完整逐帧图集、原始运行记录、隔离测试环境、旧的本机交接草稿、重复压缩包和密钥保留在本地。
