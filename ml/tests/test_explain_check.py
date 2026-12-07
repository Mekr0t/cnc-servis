import json
from pathlib import Path

import explain_check as ec
import train as t
from test_train import synthetic


def test_report_on_quick_run(tmp_path: Path) -> None:
    data = tmp_path / "clean.parquet"
    synthetic().to_parquet(data, index=False)
    out = tmp_path / "reports"
    t.run(data, out, out / "figures", quick=True)
    reports = tmp_path / "shap_out"
    report = ec.run(data, out / "metrics.json", reports, reports / "figures")

    assert json.loads((reports / "shap.json").read_text(encoding="utf-8")) == report
    assert (reports / "figures" / "09_shap_importance.png").exists()
    assert set(report["per_mode"]) == {"TWF", "HDF", "PWF", "OSF"}
    ranking = report["global_mean_abs_contribution"]
    assert [r["mean_abs"] for r in ranking] == sorted(
        (r["mean_abs"] for r in ranking), reverse=True
    )
    assert set(report["flagged_top3_share_overall"]) == {"n", *ec.KEY_FEATURES}
