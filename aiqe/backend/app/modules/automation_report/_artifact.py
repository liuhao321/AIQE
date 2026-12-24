from pathlib import Path
LINK_TTL_SECONDS = 3600
def execution_artifact_info(workspace_path, project_id, plan_id, exec_path):
    p=Path(exec_path)
    return {"artifactObject": None, "downloadUrl": "", "artifactPath": str(p), "artifactAvailable": p.exists()}
