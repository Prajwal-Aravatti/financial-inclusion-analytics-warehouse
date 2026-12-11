"""End-to-end reproducible pipeline: generate -> load -> profile -> dbt build/tests -> KPI checks."""
import os
import subprocess
import sys
import sysconfig
from pathlib import Path

ROOT = Path(__file__).resolve().parent
DB = ROOT / "warehouse.duckdb"


def build_env():
    env = os.environ.copy()
    env["PYTHONUTF8"] = "1"
    scripts = {
        sysconfig.get_path("scripts"),
        sysconfig.get_path("scripts", "nt_user"),
        str(Path(sys.executable).resolve().parent),
    }
    extra = [p for p in scripts if p and Path(p).exists()]
    env["PATH"] = os.pathsep.join(extra + [env.get("PATH", "")])
    return env


def run_step(label, script, env):
    print(f"[{label}] {script}")
    subprocess.run([sys.executable, str(ROOT / script)], cwd=ROOT, env=env, check=True)


def main():
    env = build_env()
    for p in (DB, ROOT / "warehouse.duckdb.wal"):
        if p.exists():
            p.unlink()

    run_step("1/6", "generator/generate_data.py", env)
    run_step("2/6", "load/load_raw.py", env)
    run_step("3/6", "load/profile_data.py", env)
    run_step("4/6", "quality/catch_matrix.py", env)
    run_step("5/6", "quality/validate_kpis.py", env)
    run_step("6/6", "hand_check.py", env)
    print("\nPipeline complete. Launch dashboard with:\n  streamlit run dashboard/app.py")


if __name__ == "__main__":
    main()
