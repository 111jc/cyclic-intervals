"""Verify the selected research packages from fresh copies. Requires Python 3.10+."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
from concurrent.futures import ThreadPoolExecutor

ROOT = Path(__file__).resolve().parent
PAYLOAD = ("source", "evidence", "paper", "checks")


def is_edition(name):
    return name == "CITATION.cff" or name.startswith("paper/")


def check_manifest(manifest, base, skip_edition=False):
    names = set()
    for line in manifest.read_text(encoding="utf-8-sig").splitlines():
        if not line.strip():
            continue
        expected, name = line.split(maxsplit=1)
        if skip_edition and is_edition(name):
            continue
        path = (base / name.removeprefix("*")).resolve()
        if not path.is_relative_to(base.resolve()) or path in names:
            raise ValueError(f"Invalid manifest entry: {name}")
        if hashlib.sha256(path.read_bytes()).hexdigest() != expected.lower():
            raise ValueError(f"SHA-256 mismatch: {name}")
        names.add(path)
    if not names:
        raise ValueError(f"Empty manifest: {manifest.name}")
    return names


def checked_payload(project, skip_edition=False):
    listed = check_manifest(project / "FILES.sha256", project, skip_edition=skip_edition)
    actual = {f.resolve() for name in PAYLOAD for f in (project / name).rglob("*")
              if f.is_file() and not {".lake", "__pycache__"}.intersection(f.relative_to(project).parts)}
    actual.update((project / f).resolve() for f in ("checks.json","CITATION.cff") if (project / f).is_file())
    if skip_edition:
        actual = {f for f in actual if not is_edition(f.relative_to(project).as_posix())}
    if listed != actual:
        raise ValueError(f"Inventory differs from FILES.sha256: {listed ^ actual}")
    embedded = sorted(f for f in listed if f.name == "SHA256SUMS.txt")
    for manifest in embedded:
        check_manifest(manifest, manifest.parent)
    return len(listed), len(embedded)


def refresh_edition(project):
    """Bind an explicitly revised reading edition, preserving all existing research-input digests."""
    checked_payload(project, skip_edition=True)
    manifest = project / "FILES.sha256"
    rows = {}
    for line in manifest.read_text(encoding="utf-8").splitlines():
        digest, name = line.split(maxsplit=1)
        if not is_edition(name):
            rows[name] = digest
    candidates = [project / "CITATION.cff", *(project / "paper").rglob("*")]
    for file in candidates:
        if file.is_file():
            rows[file.relative_to(project).as_posix()] = hashlib.sha256(file.read_bytes()).hexdigest()
    with tempfile.NamedTemporaryFile(dir=project, delete=False) as updated:
        updated.write("".join(f"{rows[name]}  {name}\n" for name in sorted(rows)).encode())
    Path(updated.name).replace(manifest)
    print(f"Updated reading-edition hashes for {project.name}. Original research hashes verified.")


def environment(lean_bin):
    env = os.environ.copy()
    for key in ("PYTHONOPTIMIZE", "LEAN_PATH", "LEAN_SRC_PATH", "LEAN_SYSROOT"):
        env.pop(key, None)
    env.update(PYTHONUTF8="1", PYTHONIOENCODING="utf-8", PYTHONDONTWRITEBYTECODE="1", NO_COLOR="1")
    if lean_bin:
        env["PATH"] = str(lean_bin.resolve()) + os.pathsep + env["PATH"]
        env["LEAN_BIN"] = str(lean_bin.resolve())
    return env


def run_project(project, log_dir, lean_bin):
    spec = json.loads((project / "checks.json").read_text(encoding="utf-8"))
    log_dir.mkdir(parents=True, exist_ok=True)
    log_path = log_dir / (project.name + ".log")
    # Write a complete result atomically, including the failing command on an error.
    with tempfile.NamedTemporaryFile(mode="w", encoding="utf-8", dir=log_dir, delete=False) as log:
        outcome = True
        try:
            payload, manifests = checked_payload(project)
            print(f"Project: {project.name}\nSHA-256: {payload} files; {manifests} original manifests.", file=log)
            env = environment(lean_bin)
            with tempfile.TemporaryDirectory(prefix="research-") as tmp:
                stage = Path(tmp)
                for name in ("source", "evidence", "checks"):
                    if (project / name).is_dir():
                        shutil.copytree(project / name, stage / name, ignore=shutil.ignore_patterns(".lake", "__pycache__"))
                print("Fresh source copy; no prior build cache.", file=log)
                if any((stage / "source").rglob("*.lean")):
                    lean = shutil.which("lean", path=env["PATH"])
                    if not lean:
                        raise RuntimeError("Lean is missing. Supply --lean-bin for Lean 4.19.0.")
                    toolchain = next((stage / "source").rglob("lean-toolchain"))
                    version = subprocess.check_output([lean, "--version"], cwd=toolchain.parent, env=env, encoding="utf-8")
                    print(version.strip(), file=log)
                    if "version 4.19.0," not in version:
                        raise RuntimeError("Expected Lean 4.19.0")
                for step in spec:
                    cwd = stage / step.get("cwd", "source")
                    args = step["args"].copy()
                    label = " ".join(args)
                    if args[0] == "python":
                        args[0] = sys.executable
                    elif args[0].startswith("./"):
                        args[0] = str((cwd / args[0]).resolve())
                    else:
                        args[0] = shutil.which(args[0], path=env["PATH"]) or args[0]
                    step_env = dict(env)
                    if step.get("lean_path"):
                        step_env["LEAN_PATH"] = str((cwd / step["lean_path"]).resolve())
                    print(f"\n[{cwd.relative_to(stage).as_posix()}] $ {label}", file=log, flush=True)
                    result = subprocess.run(args, cwd=cwd, env=step_env, capture_output=True,
                                            text=True, encoding="utf-8", errors="replace")
                    for part in (result.stdout, result.stderr):
                        # Discard volatile working-directory prefixes in published logs.
                        if part:
                            part = part.replace(str(stage), "<build>").replace(str(Path.home()), "<home>")
                            print(part.rstrip(), file=log)
                    if result.returncode:
                        raise RuntimeError(f"{label} exited with {result.returncode}")
                    if any(token in result.stdout + result.stderr for token in
                           ("declaration uses 'sorry'", "sorryAx", "Lean.ofReduceBool", "PANIC at")):
                        raise RuntimeError(f"Unexpected proof dependency or panic in {label}")
                    if "expect_stdout" in step:
                        path = cwd / step["expect_stdout"]
                        expected = path.read_text(encoding="utf-8-sig")
                        if path.suffix == ".json":
                            matched = json.loads(result.stdout) == json.loads(expected)
                        else:
                            matched = result.stdout.splitlines() == expected.splitlines()
                        if not matched:
                            raise ValueError(f"Output differs from {path.name}")
                        print(f"Matched {path.name}.", file=log)
                    print("Exit 0", file=log, flush=True)
            print("\nPASS", file=log)
        except Exception as error:
            outcome = False
            print(f"\nFAIL: {type(error).__name__}: {error}", file=log)
        temporary = Path(log.name)
    temporary.replace(log_path)
    print(f"{project.name}: {'PASS' if outcome else 'FAIL'} ({log_path.name})", flush=True)
    return outcome


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("projects", nargs="*", help="project IDs; default is every mathematical project")
    parser.add_argument("--list", action="store_true")
    parser.add_argument("--refresh-edition", action="store_true",
                        help="update only paper/ and CITATION.cff hashes after intentional author edits")
    parser.add_argument("--jobs", type=int, default=1)
    parser.add_argument("--lean-bin", type=Path, default=os.environ.get("LEAN_BIN"))
    parser.add_argument("--log-dir", type=Path, default=Path("verification-run"))
    options = parser.parse_args()
    if (ROOT / "checks.json").is_file():
        available = {ROOT.name: ROOT}
        defaults = [ROOT.name]
    else:
        available = {p.parent.name: p.parent for p in (ROOT / "projects").glob("*/checks.json")}
        defaults = sorted(available)
        for path in (ROOT.parent / "applied").glob("*/checks.json"):
            available[path.parent.name] = path.parent
    if options.list:
        print("\n".join(sorted(available)))
        return
    names = list(dict.fromkeys(options.projects or defaults))
    if not names or set(names) - available.keys() or options.jobs < 1:
        parser.error("Choose project IDs from --list and a positive --jobs value.")
    if options.refresh_edition:
        if len(names) != 1:
            parser.error("--refresh-edition requires a single project.")
        refresh_edition(available[names[0]])
        return
    with ThreadPoolExecutor(max_workers=options.jobs) as pool:
        futures = [pool.submit(run_project, available[name], options.log_dir.resolve(), options.lean_bin)
                   for name in names]
        results = [future.result() for future in futures]
    if not all(results):
        raise SystemExit(1)


if __name__ == "__main__":
    main()
