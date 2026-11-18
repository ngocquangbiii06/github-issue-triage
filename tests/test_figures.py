import json

import pandas as pd
import pytest
from PIL import Image

import make_figures as figures
import make_readme_tables as tables


def assert_png(path):
    assert path.stat().st_size > 0
    with Image.open(path) as image:
        assert image.format == "PNG"
        assert image.width >= 800
        assert round(image.info["dpi"][0]) == 150
        assert image.convert("RGB").getpixel((0, 0)) == (255, 255, 255)


def test_plot_component_split(tmp_path):
    issues = pd.DataFrame({"component": ["data_display", "multi", None], "split": ["dev", "test", "dev"]})
    output = tmp_path / "component_split.png"
    figures.plot_component_split(issues, output)
    assert_png(output)


def test_plot_label_provenance(tmp_path):
    families = {
        name: {"final_human": 3, "final_bot": 2, "final_unknown": 1}
        for name in ("type", "feature", "area")
    }
    output = tmp_path / "label_provenance.png"
    figures.plot_label_provenance({"families": families}, output)
    assert_png(output)


def test_plot_confusion_handles_empty_rows_and_abstentions(tmp_path):
    report = {
        "labels": ["input_widgets", "data_display"],
        "confusion_columns": ["input_widgets", "data_display", "no_prediction"],
        "confusion_matrix": [[2, 1, 1], [0, 0, 0]],
    }
    output = tmp_path / "confusion_llm.png"
    figures.plot_confusion(report, "Groq LLM", output)
    assert_png(output)


def test_plot_dev_prompt_runs(tmp_path):
    runs = [
        {"prompt_version": "component_v1", "n_selected": 10, "macro_f1": 0.6},
        {"prompt_version": "component_v2", "n_selected": 10, "seed": 7, "macro_f1": 0.8},
    ]
    output = tmp_path / "dev_prompt_runs.png"
    figures.plot_dev_prompt_runs(runs, 0.7, output)
    assert_png(output)


def test_missing_sources_are_skipped(tmp_path, capsys):
    figures.main(tmp_path)

    assert list(tmp_path.rglob("*.png")) == []
    assert "data/raw" in capsys.readouterr().err


def write_json(path, data):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data), encoding="utf-8")


@pytest.mark.parametrize("use_snapshot", [False, True])
def test_main_uses_report_formats_and_skips_dev_checkpoints(tmp_path, monkeypatch, use_snapshot):
    labels = ["input_widgets", "data_display"]
    tfidf = {"confusion_matrix": [[3, 1], [1, 2]], "dev_cv_macro_f1": 0.7}
    reports = tmp_path / "reports"
    write_json(reports / "results_component_baseline.json", {"labels": labels, "results": {"tfidf": tfidf}})
    write_json(reports / "results_llm_test.json", {
        "complete": True, "labels": labels, "confusion_columns": [*labels, "no_prediction"],
        "confusion_matrix": [[3, 0, 1], [1, 2, 0]],
    })
    finished = {"complete": True, "prompt_version": "component_v1", "n_selected": 10, "macro_f1": 0.6}
    live_runs = reports / "llm_dev_runs"
    runs_dir = tmp_path / "snapshot" if use_snapshot else live_runs
    write_json(runs_dir / "finished.json", finished)
    write_json(runs_dir / "checkpoint.json", {**finished, "complete": False, "macro_f1": 0.4})
    if use_snapshot:
        write_json(live_runs / "ignored.json", {**finished, "macro_f1": 0.9})

    captured = []
    monkeypatch.setattr(figures, "plot_dev_prompt_runs", lambda *args: captured.append(args))
    if use_snapshot:
        figures.main(tmp_path, dev_runs_dir=runs_dir)
    else:
        figures.main(tmp_path)

    out = reports / "figures"
    assert_png(out / "confusion_tfidf.png")
    assert_png(out / "confusion_llm.png")
    assert captured == [([finished], 0.7, out / "dev_prompt_runs.png")]


def test_readme_figure_block_embeds_only_existing_images(tmp_path):
    readme = tmp_path / "README.md"
    readme.write_text("## Results\n\n<!-- AUTO:figures -->\n<!-- /AUTO:figures -->\n", encoding="utf-8")
    path = tmp_path / "reports/figures/component_split.png"
    path.parent.mkdir(parents=True)
    Image.new("RGB", (1, 1)).save(path)
    (path.parent / "confusion_llm.png").mkdir()
    Image.new("RGB", (1, 1)).save(path.parent / "unrelated.png")

    tables.main(tmp_path)

    block = readme.read_text(encoding="utf-8")
    assert "![Component split](reports/figures/component_split.png)" in block
    assert block.count("![") == 1
    assert "confusion_llm.png" not in block
    assert "unrelated.png" not in block


@pytest.mark.parametrize("metadata", [{"complete": False}, {}, {"complete": 1}])
def test_incomplete_llm_figures_are_not_embedded_and_are_removed(tmp_path, metadata):
    readme = tmp_path / "README.md"
    readme.write_text("<!-- AUTO:figures -->\n<!-- /AUTO:figures -->\n", encoding="utf-8")
    path = tmp_path / "reports/figures/confusion_llm.png"
    path.parent.mkdir(parents=True)
    Image.new("RGB", (1, 1)).save(path)
    write_json(tmp_path / "reports/results_llm_test.json", {
        **metadata, "labels": ["data_display"], "confusion_matrix": [[1]],
    })

    tables.main(tmp_path)
    assert "confusion_llm.png" not in readme.read_text(encoding="utf-8")
    figures.main(tmp_path)
    assert not path.exists()


def test_corrupt_report_aborts_figure_generation(tmp_path):
    path = tmp_path / "reports/results_llm_test.json"
    path.parent.mkdir()
    path.write_text("{", encoding="utf-8")
    with pytest.raises(ValueError, match=path.name):
        figures.main(tmp_path)
