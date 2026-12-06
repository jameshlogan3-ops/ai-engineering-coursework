"""Scale test: time intake and the nine checks on large synthetic files.

  python scale_test.py                 # 10,000 and 100,000 rows
  python scale_test.py --rows 50000    # one size

Rows are synthetic and seeded, so every run uses the same data.
Results are printed and saved to results/scale/scale_results.json.
"""
import argparse
import csv
import json
import random
import time
from pathlib import Path

from checks import run_checks
from intake import load_file

HERE = Path(__file__).resolve().parent
FIELDS = ["record_type", "record_id", "system_id", "account_type", "owner", "status",
          "has_mfa", "sso_enabled", "last_login_days", "vault_managed", "last_rotated_days",
          "rotation_policy_days", "shared_account", "interactive_login", "privilege_level",
          "system_tier", "standing_or_jit", "approved_by_present"]


def make_rows(n, seed=7):
    rnd = random.Random(seed)
    tf = lambda p: "true" if rnd.random() < p else "false"
    rows = []
    for i in range(n):
        if rnd.random() < 0.05:
            rows.append({"record_type": "asset", "record_id": f"HOST-{i:06d}",
                         "system_id": f"sys-{i % 500}",
                         "owner": "" if rnd.random() < 0.1 else f"owner{i % 300}",
                         "system_tier": str(rnd.randint(0, 3))})
            continue
        admin = rnd.random() < 0.1
        rows.append({
            "record_type": "account", "record_id": f"ACC-{i:06d}",
            "system_id": f"sys-{i % 500}",
            "account_type": "service" if rnd.random() < 0.08 else "user",
            "owner": "" if rnd.random() < 0.03 else f"owner{i % 300}",
            "status": "active" if rnd.random() < 0.9 else "disabled",
            "has_mfa": tf(0.85), "sso_enabled": tf(0.7),
            "last_login_days": str(rnd.randint(0, 400)),
            "vault_managed": tf(0.6), "last_rotated_days": str(rnd.randint(0, 200)),
            "rotation_policy_days": "90", "shared_account": tf(0.02),
            "interactive_login": tf(0.1),
            "privilege_level": "admin" if admin else "standard",
            "system_tier": str(rnd.randint(0, 3)),
            "standing_or_jit": "standing" if rnd.random() < 0.5 else "jit",
            "approved_by_present": tf(0.7),
        })
    return rows


def write_csv(rows, path):
    with open(path, "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=FIELDS, restval="")
        w.writeheader()
        w.writerows(rows)


def time_one(n, folder):
    path = folder / f"synthetic_{n}.csv"
    write_csv(make_rows(n), path)
    t0 = time.perf_counter()
    rows, _ = load_file(path)
    t1 = time.perf_counter()
    findings = run_checks(rows)
    t2 = time.perf_counter()
    path.unlink()
    return {"rows": n, "intake_s": round(t1 - t0, 3), "checks_s": round(t2 - t1, 3),
            "total_s": round(t2 - t0, 3), "findings": len(findings)}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--rows", type=int, nargs="*", default=[10_000, 100_000])
    args = ap.parse_args()
    out = HERE / "results" / "scale"
    out.mkdir(parents=True, exist_ok=True)
    results = []
    for n in args.rows:
        r = time_one(n, out)
        results.append(r)
        print(f"{r['rows']:>8,} rows | intake {r['intake_s']:.2f}s | checks {r['checks_s']:.2f}s"
              f" | total {r['total_s']:.2f}s | {r['findings']:,} findings")
    (out / "scale_results.json").write_text(json.dumps(results, indent=2), encoding="utf-8")


if __name__ == "__main__":
    main()
