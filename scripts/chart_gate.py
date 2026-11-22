from pathlib import Path
import sys

import yaml


required = {"team", "service", "env", "ai_workload_type"}
templates = {
    "Deployment": lambda spec: spec["template"],
    "CronJob": lambda spec: spec["jobTemplate"]["spec"]["template"],
}
for file in sys.argv[1:]:
    for obj in yaml.safe_load_all(Path(file).read_text()):
        if not obj:
            continue
        kind = obj["kind"]
        if kind not in templates:
            continue
        pod = templates[kind](obj["spec"])
        for metadata in (obj["metadata"], pod["metadata"]):
            labels = metadata.get("labels", {})
            if any(not str(labels.get(label, "")).strip() for label in required):
                raise SystemExit(f"{file}: {metadata} is missing a FinOps label")
