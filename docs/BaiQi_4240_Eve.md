# 白绮 · 外观与伊芙战斗语音 / BaiQi Outfit & Eve Combat Voice

Windows Steam · Phantom Blade Zero · 4240.1 · Outfit slot 7351

本版修复了旧外观包在 Steam 构建 26936481 读档进关时发生的崩溃，恢复刘海和头饰的贴图，调整换装预览的面部补光。沿用 4240 的人物网格和动作，整合 39 个中文战斗语音事件。部分大幅度动作仍可能出现裙边穿插，长武器与衣物可能相交。

Tested on Steam build 26936481. This update fixes a crash when entering the level, restores fringe and headdress textures, adjusts the lighting in the outfit preview and adds 39 Chinese combat voice events. Minor skirt clipping and weapon overlap may occur in some poses.

## 安装

1. 退出游戏。先按各自页面的说明安装 [PBZ - Outfit Framework](https://www.nexusmods.com/phantombladezero/mods/903) 和 [PBZModLoader](https://www.nexusmods.com/phantombladezero/mods/113)。
2. 从 Steam 的「管理 → 浏览本地文件」打开包含 ProjectPBZ 和 platform 的游戏根目录。升级时先备份旧版白绮文件。把旧版白绮外观三件套移到加载目录外，避免两个服装包占用 7351。其他使用相同槽位的外观也会冲突。
3. 将本包中的 ProjectPBZ 文件夹合并到游戏根目录。保留文件夹结构。已内置伊芙战斗音效，请勿同时安装全局 CombatOnly 替换包。
4. 在游戏的「角色 → 外观」中选择白绮，用右侧开关切换外套。选择中文配音即可启用白绮专属战斗音效。对白、剧情和其他角色沿用原声。
5. 如果之前在 ProjectPBZ/PBZModLoader/mods.ini 中停用过 baiqi-native-skin 或 baiqi-voice，请在 [Mods] 下将相应值设为 1。

## 卸载与回退

退出游戏，按 manifest.json 中列出的路径撤下本次安装的文件。三个容器各含 .pak、.utoc、.ucas。保留其他 Mod 共用的组件。升级前有备份时，将旧版文件放回原处。如只想关闭战斗语音，在 mods.ini 的 [Mods] 中设 baiqi-voice=0，重启游戏。

## Installation

1. Exit the game. Install [PBZ - Outfit Framework](https://www.nexusmods.com/phantombladezero/mods/903) and [PBZModLoader](https://www.nexusmods.com/phantombladezero/mods/113) separately.
2. Back up any previous BaiQi installation and move the older outfit trio outside the mod folder. Avoid other outfits on slot 7351 and the global CombatOnly voice replacer.
3. Merge the included ProjectPBZ folder into the game directory containing ProjectPBZ and platform. Keep the folder structure intact.
4. Choose BaiQi (白绮) under Character → Appearance. Toggle the coat in the options on the right. Select Chinese voice audio for Eve's combat sounds. The voice adapter targets the local player wearing BaiQi. Story dialogue and other outfits retain their original voices.

To uninstall, exit the game and remove the installed files listed in manifest.json. Keep shared dependencies and restore any prior backups. To disable combat voice alone, set baiqi-voice=0 under [Mods] in ProjectPBZ/PBZModLoader/mods.ini and restart.

## 致谢 / Credits

- 白绮外观、材质与语音适配 / Outfit, materials and voice integration — XenoAmess
- 伊芙战斗语音整理 / Combat voice source — limbic7, [Chinese Female Voice for Soul](https://www.nexusmods.com/phantombladezero/mods/599), [SoulFemaleVoice CombatOnly V1.3, file 3368](https://www.nexusmods.com/phantombladezero/mods/599?tab=files&file_id=3368)
- 伊芙战斗录音 / Original Eve combat recordings — SHIFT UP, Stellar Blade (剑星)
- PBZ - Outfit Framework — MelinaYor · PBZModLoader — LLKKFF
- Phantom Blade Zero (影之刃零) — S-GAME

非官方玩家作品。AI 工具参与代码编写、模型调优、测试与文案制作。Unofficial fan mod. AI tools assisted with code, model iteration, testing and documentation.
