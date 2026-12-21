"use strict";

const assert = require("node:assert/strict");
const fs = require("node:fs");
const path = require("node:path");
const { test } = require("node:test");
const vm = require("node:vm");

const script = fs.readFileSync(path.join(__dirname, "../../mods/baiqi-native-skin/main.js"), "utf8");

test("BaiQi preview fill stays on the preview and original materials return on release", () => {
    const baiqi = "/HuaShira/Mods/BaiQi054/Standalone/SK_BaiQi.SK_BaiQi";
    const ids = { 18: "91b65b1c08c340", 29: "600ffca10dcd32", 30: "9dc4d93519838e" };
    function mesh() {
        const original = {};
        for (const [index, id] of Object.entries(ids)) {
            const name = "MI_BaiQi_" + id;
            original[index] = { path: "/HuaShira/Mods/BaiQi054/Shared/Native/Materials/" + name + "." + name };
        }
        const materials = { ...original };
        return {
            original, materials,
            GetSkeletalMeshAsset: () => ({ path: baiqi }),
            GetMaterial: index => materials[index],
            SetMaterial: (index, material) => { materials[index] = material; },
            CreateDynamicMaterialInstance(index) {
                const values = new Map();
                return materials[index] = {
                    values,
                    SetTextureParameterValueByInfo: (key, image) => values.set(key, image),
                    K2_GetTextureParameterValueByInfo: key => values.get(key),
                    SetScalarParameterValueByInfo: (key, value) => values.set(key.Name, value),
                    K2_GetScalarParameterValueByInfo: key => values.get(key.Name),
                };
            },
        };
    }
    const player = mesh();
    const preview = mesh();
    let active = { Mesh: preview };
    const ue = {
        KismetSystemLibrary: { IsValid: Boolean, GetPathName: x => x.path },
        Object: { Load: path => ({ path }) },
        MaterialParameterInfo: class {},
        EMaterialParameterAssociation: { LayerParameter: 1 },
        GameplayStatics: {
            GetPlayerPawn: () => ({ Mesh: player }),
            GetGameMode: () => ({ getActivePreviewDoll: () => active }),
        },
    };
    const plugin = {};
    let update;
    vm.runInNewContext(script, {
        exports: plugin,
        require: name => name === "ue" ? ue : { argv: { getByName: () => ({}) } },
        setInterval: task => { update = task; },
        clearInterval: () => {},
    });
    update();
    for (const slot of Object.keys(ids)) {
        assert.equal(player.materials[slot].values.get("Intensity"), .0012);
        assert.equal(preview.materials[slot].values.get("Intensity"), .022);
    }
    active = undefined;
    update();
    assert.deepEqual(preview.materials, preview.original);
    plugin.stop();
    assert.deepEqual(player.materials, player.original);
});
