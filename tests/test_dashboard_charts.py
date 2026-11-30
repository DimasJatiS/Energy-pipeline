import charts
import pandas as pd


def test_gas_share_bar_puts_values_in_axis_labels_not_text_marks():
    latest = pd.DataFrame({"country_code": ["SGP", "IDN"], "country_name": ["Singapore", "Indonesia"],
                           "year": [2025, 2025], "gas_share_pct": [91.08, 11.6]})
    spec = charts.gas_share_bar(latest).to_dict()
    marks = [layer.get("mark") for layer in spec.get("layer", [spec])]
    assert all((m if isinstance(m, str) else m["type"]) != "text" for m in marks)  # black text vanished in dark mode
    assert spec["encoding"]["y"]["field"] == "label"
    assert sorted(spec["datasets"][spec["data"]["name"]], key=lambda r: r["label"])[0]["label"] == "Indonesia · 11.6 %"
