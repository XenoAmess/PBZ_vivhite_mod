"use strict";

const UE = require("ue");
const { argv } = require("puerts");

const root = "/HuaShira/Mods/BaiQi054/Shared/Native";
const baiqiMesh = "/HuaShira/Mods/BaiQi054/Standalone/SK_BaiQi.SK_BaiQi";
const parentPath = "/AkashaEffects/MaterialLibrary/Template/Character/MAI_Equipment_Emissive.MAI_Equipment_Emissive";
const slots = [
    { index: 18, id: "91b65b1c08c340", normal: "T_BaiQiNative_BodyNeckOverlap", mix: "T_BaiQiNative_Mix", specular: .15, normalStrength: .55 },
    { index: 29, id: "600ffca10dcd32", normal: "T_BaiQiNative_NeckBridge", mix: "T_BaiQiMix_600ffca10dcd32", specular: .16, normalStrength: .70 },
    { index: 30, id: "9dc4d93519838e", normal: "T_BaiQiNative_FaceRelief_neutral", mix: "T_BaiQiMix_9dc4d93519838e", specular: .19, normalStrength: .75, face: true },
];
const shadowFill = .0012;
// The appearance screen uses a hard side light. Keep the world lighting unchanged.
const previewFill = .022;
const replacements = new Map();
let assets;
let lastError;

function valid(object) {
    try { return Boolean(object && UE.KismetSystemLibrary.IsValid(object)); }
    catch (_) { return false; }
}

function objectPath(object) {
    return valid(object) ? UE.KismetSystemLibrary.GetPathName(object) : "";
}

function load(path) {
    const asset = UE.Object.Load(path);
    if (!valid(asset)) throw new Error(`Missing BaiQi skin dependency ${path}`);
    return asset;
}

function texture(name) {
    return load(`${root}/Textures/${name}.${name}`);
}

function layer(name, index) {
    const parameter = new UE.MaterialParameterInfo();
    parameter.Name = name;
    parameter.Association = UE.EMaterialParameterAssociation.LayerParameter;
    parameter.Index = index;
    return parameter;
}

function prepareAssets() {
    const parent = load(parentPath);
    const faceEmission = texture("T_BaiQi104MaskedEmissive");
    return { parent, slots: slots.map(row => {
        const albedo = texture(`T_BaiQiNative_${row.id}`);
        const name = `MI_BaiQi_${row.id}`;
        return { ...row, path: `${root}/Materials/${name}.${name}`,
            maps: [
                [layer("Albedo", 0), albedo], [layer("Normal", 0), texture(row.normal)],
                [layer("Mix", 0), texture(row.mix)], [layer("Albedo", 1), row.face ? faceEmission : albedo],
            ],
            values: [
                [layer("Specular", 0), row.specular], [layer("Normal Strength", 0), row.normalStrength],
                [layer("EyeAdaptionIntensity", 1), 0], [layer("Intensity", 1), shadowFill],
            ],
        };
    }) };
}

function apply(mesh, isPreview) {
    let rows = replacements.get(mesh);
    if (!rows) {
        rows = new Map();
        replacements.set(mesh, rows);
    }
    const complete = rows.size === assets.slots.length;
    for (const row of assets.slots) {
        const material = mesh.GetMaterial(row.index);
        const previous = rows.get(row.index);
        if (previous && material === previous.dynamic) continue;
        if (objectPath(material) !== row.path) {
            rows.delete(row.index);
            continue;
        }
        const dynamic = mesh.CreateDynamicMaterialInstance(row.index, assets.parent, `BaiQiNativeSkin${row.index}`);
        if (!valid(dynamic)) throw new Error(`Could not create BaiQi skin material ${row.index}`);
        try {
            for (const [parameter, image] of row.maps) {
                dynamic.SetTextureParameterValueByInfo(parameter, image);
                if (objectPath(dynamic.K2_GetTextureParameterValueByInfo(parameter)) !== objectPath(image)) {
                    throw new Error(`Could not apply skin texture ${parameter.Name}`);
                }
            }
            for (const [parameter, baseValue] of row.values) {
                const value = isPreview && String(parameter.Name) === "Intensity" ? previewFill : baseValue;
                dynamic.SetScalarParameterValueByInfo(parameter, value);
                if (Math.abs(dynamic.K2_GetScalarParameterValueByInfo(parameter) - value) > .00001) {
                    throw new Error(`Could not apply skin scalar ${parameter.Name}`);
                }
            }
        } catch (failure) {
            mesh.SetMaterial(row.index, material);
            throw failure;
        }
        rows.set(row.index, { original: material, dynamic });
    }
    if (!complete && rows.size === assets.slots.length) {
        console.log("[PBZMOD] BaiQi native skin applied to " + objectPath(mesh));
    }
}

function restore(mesh, rows) {
    if (!valid(mesh) || !rows) return;
    for (const [index, { original, dynamic }] of rows) {
        if (mesh.GetMaterial(index) === dynamic) mesh.SetMaterial(index, original);
    }
}

function baiqi(mesh) {
    return valid(mesh) && objectPath(mesh.GetSkeletalMeshAsset()) === baiqiMesh;
}

function update() {
    const context = argv.getByName("GameInstance");
    if (!valid(context)) return;
    const pawn = UE.GameplayStatics.GetPlayerPawn(context, 0);
    const mode = UE.GameplayStatics.GetGameMode(context);
    const preview = valid(mode) && mode.getActivePreviewDoll && mode.getActivePreviewDoll();
    const meshes = new Set([valid(pawn) && pawn.Mesh, valid(preview) && preview.Mesh].filter(baiqi));
    for (const [mesh, rows] of replacements) {
        if (meshes.has(mesh)) continue;
        restore(mesh, rows);
        replacements.delete(mesh);
    }
    if (!meshes.size) return;
    if (!assets) assets = prepareAssets();
    for (const mesh of meshes) {
        try {
            apply(mesh, valid(preview) && mesh === preview.Mesh);
        } catch (failure) {
            restore(mesh, replacements.get(mesh));
            replacements.delete(mesh);
            throw failure;
        }
    }
}

const timer = setInterval(() => {
    try {
        update();
        lastError = undefined;
    } catch (error) {
        const message = String(error && error.message || error);
        if (message !== lastError) console.log("[PBZMOD] BaiQi native skin: " + message);
        lastError = message;
    }
}, 400);

exports.stop = () => {
    clearInterval(timer);
    for (const [mesh, rows] of replacements) restore(mesh, rows);
    replacements.clear();
};
