"use strict";

const UE = require("ue");
const { argv } = require("puerts");

const MESH = "/HuaShira/Mods/BaiQi054/Standalone/SK_BaiQi.SK_BaiQi";
const IDLE = "/HuaShira/Characters/Hero/Hero_Hun/Animation/Locomotion/Unarmed/Idle/Hun_Unarmed_Idle_Loop.Hun_Unarmed_Idle_Loop";
function valid(value) {
    try { return Boolean(value && UE.KismetSystemLibrary.IsValid(value)); }
    catch (_) { return false; }
}

function armDrop(mesh, shoulder, wrist) {
    return mesh.GetSocketLocation(shoulder).Z - mesh.GetSocketLocation(wrist).Z;
}

exports.monitor = function monitor(log) {
    let current;
    let poseReady = false;
    let recoveryTicks = 0;
    let straightTicks = 0;
    let idle;
    let restoredSetting;
    function releasePreview() {
        if (restoredSetting !== undefined && valid(current)) {
            try { current.SetDisablePostProcessBlueprint(restoredSetting); }
            catch (error) { log("PREVIEW_RELEASE " + String(error)); }
        }
        restoredSetting = undefined;
        current = undefined;
        poseReady = false;
        recoveryTicks = 0;
        straightTicks = 0;
    }
    const timer = setInterval(() => {
        try {
            const context = argv.getByName("GameInstance");
            if (!valid(context)) return;
            const mode = UE.GameplayStatics.GetGameMode(context);
            const doll = valid(mode) && mode.getActivePreviewDoll && mode.getActivePreviewDoll();
            const mesh = valid(doll) && doll.Mesh;
            const asset = valid(mesh) && mesh.GetSkeletalMeshAsset();
            if (!valid(asset) || UE.KismetSystemLibrary.GetPathName(asset) !== MESH) {
                releasePreview();
                return;
            }
            if (mesh !== current) {
                releasePreview();
                current = mesh;
            }
            const driver = armDrop(mesh, "upperarm_l", "hand_l");
            const visible = armDrop(mesh, "BaiQi_J_Bip_L_UpperArm", "BaiQi_J_Bip_L_Hand");
            const disabled = mesh.GetDisablePostProcessBlueprint();
            if (!disabled && visible > 19) {
                if (!poseReady) log("PREVIEW_POSE driver=" + driver.toFixed(1) + " visible=" + visible.toFixed(1));
                poseReady = true;
                straightTicks = 0;
                recoveryTicks = 0;
                return;
            }
            // The wardrobe can reconfigure the existing component without replacing the doll.
            if (recoveryTicks > 0 && --recoveryTicks > 0) return;
            if (!disabled && poseReady && ++straightTicks < 2) return;
            idle = valid(idle) ? idle : UE.Object.Load(IDLE);
            if (!valid(idle)) return;
            if (restoredSetting === undefined) restoredSetting = disabled;
            log("PREVIEW_IDLE_RESET driver=" + driver.toFixed(1) + " visible=" + visible.toFixed(1) +
                " disabled=" + disabled);
            if (disabled) mesh.SetDisablePostProcessBlueprint(false);
            mesh.PlayAnimation(idle, true);
            mesh.SetPosition(Math.max(0.05, mesh.GetPosition()), false);
            poseReady = false;
            straightTicks = 0;
            recoveryTicks = 5;
        } catch (error) {
            clearInterval(timer);
            releasePreview();
            log("PREVIEW_ERROR " + String(error));
        }
    }, 180);
    return () => {
        clearInterval(timer);
        releasePreview();
    };
};
