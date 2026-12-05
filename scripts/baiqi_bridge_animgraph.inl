
#include "AnimGraphNode_PoseDriver.h"
#include "Animation/AnimData/IAnimationDataController.h"
#include "Animation/AnimSequence.h"
#include "Animation/PoseAsset.h"
#include "AssetRegistry/AssetRegistryModule.h"
#include "Curves/RichCurve.h"
#include "Misc/PackageName.h"

static UPoseAsset* MakeBaiQiSkirtPose(UAnimBlueprint* Blueprint, float TravelCm)
{
    USkeleton* Skeleton = Blueprint->TargetSkeleton;
    const FReferenceSkeleton& Ref = Skeleton->GetReferenceSkeleton();
    UAnimSequence* Sequence = NewObject<UAnimSequence>(GetTransientPackage(), NAME_None, RF_Transient);
    Sequence->SetSkeleton(Skeleton);
    IAnimationDataController& Controller = Sequence->GetController();
    Controller.InitializeModel();
    Controller.SetFrameRate(FFrameRate(30, 1), false);
    Controller.SetNumberOfFrames(FFrameNumber(1), false);
    for (const TCHAR* Side : {TEXT("L"), TEXT("R")})
    {
        const FName BoneName(*FString::Printf(TEXT("BaiQi_J_Sec_%s_SkirtFront"), Side));
        const int32 Index = Ref.FindBoneIndex(BoneName);
        if (Index == INDEX_NONE || !Controller.AddBoneCurve(BoneName, false))
        {
            return nullptr;
        }
        const FTransform& Rest = Ref.GetRefBonePose()[Index];
        const FVector Shifted = Rest.GetTranslation() + FVector(0., 0., TravelCm);
        if (!Controller.SetBoneTrackKeys(BoneName, TArray<FVector>{Shifted, Shifted},
            TArray<FQuat>{Rest.GetRotation(), Rest.GetRotation()},
            TArray<FVector>{Rest.GetScale3D(), Rest.GetScale3D()}, false))
        {
            return nullptr;
        }
    }
    Controller.NotifyPopulated();
    const FString Name = Blueprint->GetName() + TEXT("_SkirtPose");
    const FString Folder = FPackageName::GetLongPackagePath(Blueprint->GetOutermost()->GetName());
    UPackage* Package = CreatePackage(*(Folder / Name));
    UPoseAsset* Pose = FindObject<UPoseAsset>(Package, *Name);
    if (!Pose)
    {
        Pose = NewObject<UPoseAsset>(Package, *Name, RF_Public | RF_Standalone);
        FAssetRegistryModule::AssetCreated(Pose);
    }
    const TArray<FName> PoseNames{TEXT("BaiQiSkirtSupport"), TEXT("BaiQiSkirtSupportCopy")};
    Pose->CreatePoseFromAnimation(Sequence, &PoseNames);
    Pose->ConvertSpace(true, INDEX_NONE);
    Pose->SourceAnimation = nullptr;
    Pose->MarkPackageDirty();
    return Pose->ContainsPose(PoseNames[0]) && Pose->GetTrackNames().Num() == 2 ? Pose : nullptr;
}

#include "AnimGraphNode_ComponentToLocalSpace.h"
#include "AnimGraphNode_CopyBone.h"
#include "AnimGraphNode_LinkedInputPose.h"
#include "AnimGraphNode_LocalToComponentSpace.h"
#include "AnimGraphNode_ModifyBone.h"
#include "Animation/AnimSingleNodeInstance.h"
#include "Engine/World.h"

FString UPBZModToolsLibrary::BuildBaiQiBridgeGraph(UAnimBlueprint* Blueprint, const FString& Spec)
{
	if (!Blueprint || !Blueprint->TargetSkeleton)
	{
		return TEXT("error: missing blueprint skeleton");
	}
	const TSharedPtr<FJsonObject> Plan = ParseJson(Spec);
	const TArray<TSharedPtr<FJsonValue>>* Steps = nullptr;
	if (!Plan || !Plan->TryGetArrayField(TEXT("steps"), Steps) || Steps->IsEmpty())
	{
		return TEXT("error: missing bridge steps");
	}
	const FReferenceSkeleton& Ref = Blueprint->TargetSkeleton->GetReferenceSkeleton();
	for (const TSharedPtr<FJsonValue>& Value : *Steps)
	{
		const TSharedPtr<FJsonObject> Step = Value->AsObject();
		const FName Source(*Step->GetStringField(TEXT("source")));
		const FName Target(*Step->GetStringField(TEXT("target")));
		bool bCopyTranslation = false;
		Step->TryGetBoolField(TEXT("copy_translation"), bCopyTranslation);
		const bool bGrip = bCopyTranslation &&
			((Target == TEXT("hand_l") && Source == TEXT("BaiQi_J_Bip_L_Hand")) ||
			 (Target == TEXT("hand_r") && Source == TEXT("BaiQi_J_Bip_R_Hand")));
		if (Ref.FindBoneIndex(Source) == INDEX_NONE || Ref.FindBoneIndex(Target) == INDEX_NONE ||
			!(Target.ToString().StartsWith(TEXT("BaiQi_")) || bGrip))
		{
			return FString::Printf(TEXT("error: unexpected bridge binding %s -> %s"), *Source.ToString(), *Target.ToString());
		}
	}
	UEdGraph* Graph = nullptr;
	for (UEdGraph* Candidate : Blueprint->FunctionGraphs)
	{
		if (Candidate && Candidate->GetFName() == UEdGraphSchema_K2::GN_AnimGraph)
		{
			Graph = Candidate;
			break;
		}
	}
	if (!Graph)
	{
		return TEXT("error: missing animation graph");
	}
	UAnimGraphNode_Root* Root = nullptr;
	for (UEdGraphNode* Node : TArray<UEdGraphNode*>(Graph->Nodes))
	{
		if (UAnimGraphNode_Root* Candidate = Cast<UAnimGraphNode_Root>(Node))
		{
			Root = Candidate;
		}
		else
		{
			Graph->RemoveNode(Node);
		}
	}
	if (!Root)
	{
		return TEXT("error: missing output pose");
	}
	const UEdGraphSchema* Schema = Graph->GetSchema();
	auto PosePin = [](UEdGraphNode* Node, EEdGraphPinDirection Direction)
	{
		for (UEdGraphPin* Pin : Node->Pins)
		{
			const UObject* Type = Pin->PinType.PinSubCategoryObject.Get();
			if (Pin->Direction == Direction && (Type == FPoseLink::StaticStruct() || Type == FComponentSpacePoseLink::StaticStruct()))
			{
				return Pin;
			}
		}
		return static_cast<UEdGraphPin*>(nullptr);
	};
	FGraphNodeCreator<UAnimGraphNode_LinkedInputPose> InputCreator(*Graph);
	UAnimGraphNode_LinkedInputPose* Input = InputCreator.CreateNode();
	Input->NodePosX = 0;
	InputCreator.Finalize();
	UEdGraphPin* Previous = PosePin(Input, EGPD_Output);
	auto Append = [&](UEdGraphNode* Node)
	{
		UEdGraphPin* Next = PosePin(Node, EGPD_Input);
		if (!Previous || !Next || !Schema->TryCreateConnection(Previous, Next))
		{
			return false;
		}
		Previous = PosePin(Node, EGPD_Output);
		return Previous != nullptr;
	};
	FGraphNodeCreator<UAnimGraphNode_LocalToComponentSpace> ComponentCreator(*Graph);
	UAnimGraphNode_LocalToComponentSpace* ToComponent = ComponentCreator.CreateNode();
	ToComponent->NodePosX = 240;
	ComponentCreator.Finalize();
	if (!Append(ToComponent))
	{
		return TEXT("error: input pose conversion did not connect");
	}
	int32 X = 500;
	for (const TSharedPtr<FJsonValue>& Value : *Steps)
	{
		const TSharedPtr<FJsonObject> Step = Value->AsObject();
		const FName Target(*Step->GetStringField(TEXT("target")));
		FGraphNodeCreator<UAnimGraphNode_CopyBone> CopyCreator(*Graph);
		UAnimGraphNode_CopyBone* Copy = CopyCreator.CreateNode();
		Copy->Node.SourceBone.BoneName = FName(*Step->GetStringField(TEXT("source")));
		Copy->Node.TargetBone.BoneName = Target;
		Copy->Node.bCopyRotation = true;
		bool bCopyTranslation = false;
		Step->TryGetBoolField(TEXT("copy_translation"), bCopyTranslation);
		Copy->Node.bCopyTranslation = bCopyTranslation;
		Copy->Node.ControlSpace = BCS_ComponentSpace;
		Copy->Node.Alpha = static_cast<float>(Step->GetNumberField(TEXT("weight")));
		Copy->NodePosX = X;
		X += 240;
		CopyCreator.Finalize();
		if (!Append(Copy))
		{
			return TEXT("error: rotation copy did not connect");
		}
		const TArray<TSharedPtr<FJsonValue>>* Offset = nullptr;
		if (Step->TryGetArrayField(TEXT("offset_xyzw"), Offset))
		{
			if (Offset->Num() != 4) return TEXT("error: invalid rotation offset");
			const FQuat Rotation((*Offset)[0]->AsNumber(), (*Offset)[1]->AsNumber(),
				(*Offset)[2]->AsNumber(), (*Offset)[3]->AsNumber());
			FGraphNodeCreator<UAnimGraphNode_ModifyBone> OffsetCreator(*Graph);
			UAnimGraphNode_ModifyBone* Modify = OffsetCreator.CreateNode();
			Modify->Node.BoneToModify.BoneName = Target;
			Modify->Node.Rotation = Rotation.Rotator();
			Modify->Node.RotationMode = BMM_Additive;
			Modify->Node.RotationSpace = BCS_BoneSpace;
			Modify->NodePosX = X;
			X += 240;
			OffsetCreator.Finalize();
			if (!Append(Modify))
			{
				return TEXT("error: rotation offset did not connect");
			}
		}
	}
	FGraphNodeCreator<UAnimGraphNode_ComponentToLocalSpace> LocalCreator(*Graph);
	UAnimGraphNode_ComponentToLocalSpace* ToLocal = LocalCreator.CreateNode();
	ToLocal->NodePosX = X;
	LocalCreator.Finalize();
	Root->NodePosX = X + 240;

    if (!Append(ToLocal))
    {
        return TEXT("error: local output did not connect");
    }
    const TSharedPtr<FJsonObject>* Skirt = nullptr;
    if (Plan->TryGetObjectField(TEXT("skirt_pose_driver"), Skirt))
    {
        const double Angle = (*Skirt)->GetNumberField(TEXT("target_degrees"));
        const float Radius = (*Skirt)->GetNumberField(TEXT("radius_degrees"));
        const float Full = (*Skirt)->GetNumberField(TEXT("full_weight"));
        const float Travel = (*Skirt)->GetNumberField(TEXT("travel_cm"));
        double ReleaseStart = 0.;
        double ReleaseEnd = 0.;
        double ReleaseWeight = 0.;
        const bool bRelease = (*Skirt)->TryGetNumberField(TEXT("release_start"), ReleaseStart);
        const bool bReleaseEnd = (*Skirt)->TryGetNumberField(TEXT("release_end"), ReleaseEnd);
        const bool bReleaseWeight = (*Skirt)->TryGetNumberField(TEXT("release_weight"), ReleaseWeight);
        if (Angle <= 90. || Angle >= 150. || Radius <= 0.f || Full <= 0.f || Full >= 1.f || Travel <= 0.f)
        {
            return TEXT("error: invalid skirt pose driver");
        }
        if (bRelease != bReleaseEnd || (bRelease && !(Full < ReleaseStart && ReleaseStart < ReleaseEnd && ReleaseEnd < 1.)))
        {
            return TEXT("error: invalid skirt pose release curve");
        }
        if (bReleaseWeight && !(bRelease && ReleaseWeight >= 0. && ReleaseWeight <= 1.))
        {
            return TEXT("error: invalid skirt pose release weight");
        }
        UPoseAsset* Pose = MakeBaiQiSkirtPose(Blueprint, Travel);
        if (!Pose)
        {
            return TEXT("error: skirt corrective pose did not build");
        }
        FGraphNodeCreator<UAnimGraphNode_PoseDriver> Creator(*Graph);
        UAnimGraphNode_PoseDriver* Driver = Creator.CreateNode();
        FAnimNode_PoseDriver& Node = Driver->Node;
        Node.SetPoseAsset(Pose);
        Node.DriveSource = EPoseDriverSource::Rotation;
        Node.DriveOutput = EPoseDriverOutput::DrivePoses;
        Node.RBFParams.SolverType = ERBFSolverType::Additive;
        Node.RBFParams.DistanceMethod = ERBFDistanceMethod::SwingAngle;
        Node.RBFParams.TwistAxis = BA_Y;
        Node.RBFParams.Function = ERBFFunctionType::Linear;
        Node.RBFParams.Radius = Radius;
        Node.RBFParams.WeightThreshold = 0.00001f;
        FPoseDriverTarget& Target = Node.PoseTargets.AddDefaulted_GetRef();
        Target.DrivenName = TEXT("BaiQiSkirtSupport");
        Target.bApplyCustomCurve = true;
        TArray<FVector2f> CurveKeys{{0.f, 0.f}, {Full, 1.f}};
        if (bRelease)
        {
            CurveKeys.Emplace(static_cast<float>(ReleaseStart), 1.f);
            CurveKeys.Emplace(static_cast<float>(ReleaseEnd), static_cast<float>(ReleaseWeight));
        }
        CurveKeys.Emplace(1.f, bRelease ? static_cast<float>(ReleaseWeight) : 1.f);
        for (const FVector2f& Point : CurveKeys)
        {
            const FKeyHandle Key = Target.CustomCurve.AddKey(Point.X, Point.Y);
            FRichCurveKey& Entry = Target.CustomCurve.GetKey(Key);
            Entry.InterpMode = RCIM_Cubic;
            Entry.TangentMode = RCTM_User;
            Entry.ArriveTangent = 0.f;
            Entry.LeaveTangent = 0.f;
        }
        const FRotator Flexion = FQuat(FVector::XAxisVector, FMath::DegreesToRadians(-Angle)).Rotator();
        for (const TCHAR* Side : {TEXT("L"), TEXT("R")})
        {
            Node.SourceBones.AddDefaulted_GetRef().BoneName = *FString::Printf(TEXT("BaiQi_J_Bip_%s_UpperLeg"), Side);
            Node.OnlyDriveBones.AddDefaulted_GetRef().BoneName = *FString::Printf(TEXT("BaiQi_J_Sec_%s_SkirtFront"), Side);
            Target.BoneTransforms.AddDefaulted_GetRef().TargetRotation = Flexion;
        }
        Driver->NodePosX = X + 240;
        Root->NodePosX = X + 480;
        Creator.Finalize();
        if (!Append(Driver))
        {
            return TEXT("error: skirt pose driver did not connect");
        }
    }
    if (!Schema->TryCreateConnection(Previous, Root->FindPin(TEXT("Result"), EGPD_Input)))
    {
        return TEXT("error: output pose did not connect");
    }
	FBlueprintEditorUtils::MarkBlueprintAsStructurallyModified(Blueprint);
	FKismetEditorUtilities::CompileBlueprint(Blueprint);
	if (Blueprint->Status == BS_Error || !Blueprint->GeneratedClass)
	{
		return TEXT("error: animation graph compilation failed");
	}
	Blueprint->MarkPackageDirty();
	return FString::Printf(TEXT("ok rotation steps=%d"), Steps->Num());
}

FString UPBZModToolsLibrary::SampleBaiQiBridgePose(USkeletalMesh* Mesh, UAnimSequence* Animation, float Fraction)
{
	if (!Mesh || !Animation || !Mesh->GetPostProcessAnimBlueprint())
	{
		return TEXT("error: missing editor fixture inputs");
	}
	Animation->WaitOnExistingCompression(true);
	UWorld* World = GEditor ? GEditor->GetEditorWorldContext().World() : nullptr;
	if (!World)
	{
		return TEXT("error: editor world unavailable");
	}
	USkeletalMeshComponent* Component = NewObject<USkeletalMeshComponent>(GetTransientPackage());
	Component->SetSkeletalMeshAsset(Mesh);
	Component->SetAnimationMode(EAnimationMode::AnimationSingleNode);
	Component->RegisterComponentWithWorld(World);
	Component->SetAnimation(Animation);
	Component->SetPosition(FMath::Clamp(Fraction, 0.0f, 1.0f) * Animation->GetPlayLength(), false);
	Component->TickAnimation(0.0f, false);
	Component->RefreshBoneTransforms();
	if (!Component->GetPostProcessInstance())
	{
		Component->DestroyComponent();
		return TEXT("error: post-process instance did not initialize");
	}
	const FReferenceSkeleton& Ref = Mesh->GetRefSkeleton();
	const TArray<FTransform>& Transforms = Component->GetComponentSpaceTransforms();
	if (Transforms.Num() != Ref.GetNum())
	{
		Component->DestroyComponent();
		return TEXT("error: incomplete editor pose");
	}
	FString Json = TEXT("[");
	for (int32 Index = 0; Index < Transforms.Num(); ++Index)
	{
		Json += FString::Printf(TEXT("%s{\"name\":\"%s\",%s}"), Index ? TEXT(",") : TEXT(""),
			*Ref.GetBoneName(Index).ToString(), *TransformToJson(Transforms[Index]));
	}
	Component->DestroyComponent();
	return Json + TEXT("]");
}
