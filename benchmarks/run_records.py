"""Record experiment settings and the outcome of each simulator trial."""

import hashlib
import json
import subprocess
from contextlib import contextmanager


def write_json_line(stream, record):
    stream.write(json.dumps(record) + "\n")
    stream.flush()


def file_sha256(path):
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def source_version(source):
    version = subprocess.run(
        ["git", "rev-parse", "HEAD"],
        cwd=source,
        capture_output=True,
        text=True,
        check=False,
    )
    status = subprocess.run(
        ["git", "status", "--porcelain"],
        cwd=source,
        capture_output=True,
        text=True,
        check=False,
    )
    return {
        "git_commit": version.stdout.strip() or None,
        "git_dirty": bool(status.stdout.strip()) if status.returncode == 0 else None,
    }


def write_resolved(output, settings):
    (output / "resolved.json").write_text(
        json.dumps({"format_version": 1, **settings}, indent=2) + "\n"
    )


@contextmanager
def trial_record(stream, env, **record):
    try:
        yield record
        record["status"] = "completed"
    except (Exception, KeyboardInterrupt) as error:
        record.update(
            status="interrupted" if isinstance(error, KeyboardInterrupt) else "failed",
            error_type=type(error).__name__,
            error=str(error),
        )
        raise
    finally:
        if path := getattr(env, "episode", None):
            record.update(run=path.name, episode_dir=str(path))
        try:
            write_json_line(stream, record)
        finally:
            env.close()
