"""Import a recorded rescue evaluation or training batch into local MLflow."""

import argparse
import hashlib
import json
from pathlib import Path

import mlflow
from run_records import file_sha256


def import_experiment(output, store, name):
    store.mkdir(parents=True, exist_ok=True)
    mlflow.set_tracking_uri(f"sqlite:///{store / 'tracking.db'}")
    client = mlflow.MlflowClient()
    experiment = client.get_experiment_by_name(name)
    experiment_id = (
        experiment.experiment_id
        if experiment is not None
        else client.create_experiment(name, artifact_location=(store / "artifacts").as_uri())
    )
    inputs = [output / filename for filename in ("resolved.json", "trials.jsonl")]
    settings = json.loads(inputs[0].read_text())
    if settings.get("format_version") != 1:
        raise ValueError("unsupported resolved settings format")
    trials = [json.loads(line) for line in inputs[1].read_text().splitlines()]
    if not trials:
        raise ValueError("no trial records to import")
    artifacts = (
        inputs
        + [
            output / filename
            for filename in ("chain.jsonl", "metrics.jsonl", "trace.jsonl")
            if (output / filename).is_file()
        ]
        + sorted(output.glob("*.pt"))
    )
    hashes = {path.name: file_sha256(path) for path in artifacts}
    digest = hashlib.sha256(json.dumps(hashes, sort_keys=True).encode()).hexdigest()
    existing = client.search_runs(
        [experiment_id],
        filter_string=f"tags.rcrs_bundle_sha256 = '{digest}' AND attributes.status = 'FINISHED'",
        max_results=1,
    )
    if existing:
        return existing[0].info.run_id

    with mlflow.start_run(
        experiment_id=experiment_id,
        run_name=output.name,
        tags={"rcrs_bundle_sha256": digest},
    ) as bundle:
        mlflow.log_params(
            {
                key: settings[key]
                for key in ("map", "steps", "git_commit", "git_dirty", "rounds", "learning_seed")
                if settings.get(key) is not None
            }
        )
        mlflow.log_metric("trial_count", len(trials))
        for path in artifacts:
            mlflow.log_artifact(str(path))
        mlflow.log_dict(hashes, "artifact-sha256.json")
        for trial in trials:
            tags = {"rcrs_status": trial["status"]}
            if trial.get("run"):
                tags["rcrs_episode_id"] = trial["run"]
                tags["rcrs_episode_dir"] = trial["episode_dir"]
            with mlflow.start_run(
                experiment_id=experiment_id,
                run_name=f"{trial['case_id']}:{trial['policy']}",
                nested=True,
                tags=tags,
            ):
                mlflow.log_params(
                    {
                        key: trial[key]
                        for key in (
                            "map",
                            "case_id",
                            "split",
                            "seed",
                            "policy",
                            "round",
                            "learning_seed",
                            "checkpoint",
                        )
                        if trial.get(key) is not None
                    }
                )
                mlflow.log_metrics(
                    {
                        key: float(trial[key])
                        for key in (
                            "steps",
                            "unload_step",
                            "live_unload",
                            "final_hp",
                            "arrival_timestep",
                            "episode_return",
                        )
                        if trial.get(key) is not None
                    }
                )
                mlflow.log_dict(trial, "trial.json")
        return bundle.info.run_id


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "output", type=Path, help="benchmark output with resolved.json and trials.jsonl"
    )
    parser.add_argument(
        "store", type=Path, help="local directory for the MLflow database and artifacts"
    )
    parser.add_argument("--experiment", default="rcrs")
    args = parser.parse_args()
    print(import_experiment(args.output.resolve(), args.store.resolve(), args.experiment))


if __name__ == "__main__":
    main()
