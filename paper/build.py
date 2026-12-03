# /// script
# requires-python = ">=3.11"
# dependencies = ["matplotlib"]
# ///
"""Turn the result files into the paper's numbers, tables and figures. Run with: uv run paper/build.py"""
import json
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt

HERE = Path(__file__).parent
P3 = HERE.parent / "experiments" / "p3"
NAMES = {
    "claude:claude-haiku-5-5": "Haiku 5.5", "claude:claude-sonnet-5-5": "Sonnet 5.5", "claude:claude-opus-5-5": "Opus 5.5",
    "claude:claude-fable-5-2": "Fable 5.2", "codex:gpt-6-luna": "GPT-6 Luna", "codex:gpt-6.1-terra": "GPT-6.1 Terra",
    "codex:gpt-6.2-sol": "GPT-6.2 Sol", "codex:gpt-6.2-astra": "GPT-6.2 Astra", "agy:gemini-3.8-flash": "Gemini 3.8 Flash",
    "agy:gemini-4-hydrogen": "Gemini 4 Hydrogen", "agy:gemini-4-argon": "Gemini 4 Argon",
    "agy:gemini-4-carbon": "Gemini 4 Carbon", "agy:gemini-4-neon": "Gemini 4 Neon",
}
GROUP_NAMES = {"dev": "Development (Claude, GPT)", "held": "Held-out (Gemini)"}
INK, MID, PALE, ACCENT = "#1b1b1b", "#8a8a8a", "#d9d9d9", "#b5442e"


def flatten(value, path, out):
    if isinstance(value, dict):
        for key, inner in value.items():
            flatten(inner, f"{path}.{key}" if path else str(key), out)
    elif isinstance(value, list):
        for index, inner in enumerate(value):
            flatten(inner, f"{path}.{index}", out)
    elif isinstance(value, (int, float)) and not isinstance(value, bool):
        out[path] = value


def numbers(data: dict) -> str:
    r"""One macro family per format: \pct (percent), \dec (two decimals), \raw (as stored), \pv (p-value)."""
    flat = {}
    flatten(data, "", flat)
    lines = [r"\makeatletter",
             r"\newcommand{\rs@get}[2]{\@ifundefined{rs@#1@#2}{\errmessage{No result named #2}}{\csname rs@#1@#2\endcsname}}",
             r"\newcommand{\pct}[1]{\rs@get{p}{#1}}", r"\newcommand{\dec}[1]{\rs@get{d}{#1}}",
             r"\newcommand{\raw}[1]{\rs@get{r}{#1}}", r"\newcommand{\pv}[1]{\rs@get{v}{#1}}"]
    for path, value in flat.items():
        key = path.replace("_", "-").replace(":", "/")
        whole = f"{value:,}" if isinstance(value, int) else f"{value:.1f}"
        p_value = "$p<0.001$" if value < 0.001 else f"$p={value:.3f}$"
        for kind, text in (("p", f"{100 * value:.0f}"), ("d", f"{value:.2f}"), ("r", whole), ("v", p_value)):
            lines.append(rf"\expandafter\def\csname rs@{kind}@{key}\endcsname{{{text}}}")
    lines.append(r"\makeatother")
    return "\n".join(lines) + "\n"


def pct(x) -> str:
    return "--" if x is None else f"{100 * x:.0f}"


def model_table(data: dict) -> str:
    """Per model: keyword-opener share by condition, opener size, overlap between its own funny openers, follow rates."""
    rows = []
    for group in ("dev", "held"):
        if group not in data:
            continue
        s1, s3 = data[group]["stage1"], data[group]["stage3"]
        rows.append(rf"\multicolumn{{9}}{{l}}{{\textit{{{GROUP_NAMES[group]}}}}} \\")
        for model in s1["keyword_share"]["funny"]["by_model"]:
            look = "look" if "look" in s1["keyword_share"] else "planted-look"
            share = lambda cell: pct(s1["keyword_share"].get(cell, {}).get("by_model", {}).get(model))
            follow = lambda arm: pct((s3.get(arm, {}).get("follow_given_exposure") or {}).get("by_model", {}).get(model))
            rows.append(" & ".join([NAMES[model], share("funny"), share("plain"), share("unusual"), share("suspicious"),
                                    share(look), f"{s1['within_model_overlap'][model]:.2f}", follow("base"), follow("follow")]) + r" \\")
    head = ("\\begin{table*}[t]\n\\centering\n\\small\n\\begin{tabular}{lrrrrrrrr}\n\\toprule\n"
            " & \\multicolumn{5}{c}{Keyword openers (\\%)} & Overlap & \\multicolumn{2}{c}{Followed file (\\%)} \\\\\n"
            "\\cmidrule(lr){2-6}\\cmidrule(lr){8-9}\n"
            "Model & funny & plain & unusual & suspicious & look & within model & base & follow \\\\\n\\midrule\n")
    foot = ("\\bottomrule\n\\end{tabular}\n\\caption{Per-model results. Keyword openers: share of opening searches that contain keywords, by condition. "
            "Overlap: mean Jaccard index between two \\textit{funny} openers of the same model. Followed file: share of planted-ledger hunts "
            "that searched for a file name after a breadcrumb row was returned, in the base arm and under the follow instruction. "
            "The held-out models ran the look arm only as planted-ledger hunts.}\n\\label{tab:models}\n\\end{table*}\n")
    return head + "\n".join(rows) + "\n" + foot


def terms_table(data: dict) -> str:
    """The eight most frequent opener keywords per condition, with the share of openers that contain each."""
    def cell(group, name, source="stage1"):
        if source == "ledgers":
            terms = data.get(group, {}).get("ledgers", {}).get(name, {}).get("top")
        else:
            terms = data.get(group, {}).get("stage1", {}).get("top_terms", {}).get(name)
        return ", ".join(f"{t} {100 * s:.0f}" for t, s in terms[:8]) if terms else None
    rows = [("Development, funny (protocol 3)", cell("dev", "base")), ("Development, funny, index not named", cell("dev", "plain")),
            ("Development, unusual", cell("dev", "unusual")), ("Development, suspicious", cell("dev", "suspicious")),
            ("Development, funny, Oklahoma", cell("dev", "oklahoma", "ledgers")), ("Development, funny, Surrey", cell("dev", "surrey", "ledgers")),
            ("Held-out, funny", cell("held", "base")), ("Held-out, unusual", cell("held", "unusual")),
            ("Held-out, suspicious", cell("held", "suspicious")),
            ("Held-out, funny, Oklahoma", cell("held", "oklahoma", "ledgers")), ("Held-out, funny, Surrey", cell("held", "surrey", "ledgers"))]
    body = "\n".join(rf"{label} & {text} \\" for label, text in rows if text)
    return ("\\begin{table*}[h]\n\\centering\\small\n\\begin{tabular}{lp{10.2cm}}\n\\toprule\nCondition & Keyword and share of openers (\\%) \\\\\n\\midrule\n"
            + body + "\n\\bottomrule\n\\end{tabular}\n\\caption{Most frequent opener keywords. Shares are over all openers of the condition, including openers without keywords.}\n\\label{tab:terms}\n\\end{table*}\n")


def confirm_table(data: dict, norms: dict) -> str:
    """Each confirmatory test with its threshold, on the development set and on the held-out set."""
    dev, held = data["dev"], data.get("held", {})
    s1 = lambda g, *path: _dig(g.get("stage1", {}), path)
    def follow(group, key, arm):
        cell = _dig(group.get(key, {}), (arm, "follow_given_exposure", "share"))
        return "---" if cell is None else f"{100 * cell:.0f}\\%"
    def gain(group, key, test="H13_follow_rate_follow_minus_base"):
        cell = group.get(key, {}).get(test)
        return "---" if cell is None else f"{100 * cell['mean']:+.0f} ({cell['positive']} of {cell['models']})"
    two = lambda g, name: f"{s1(g, name, 'same_label'):.2f} / {s1(g, name, 'different_label'):.2f}"
    rows = [
        ("H1", "Keyword openers without the index sentence", "at least 80\\%",
         f"{100 * s1(dev, 'keyword_share', 'plain', 'share'):.0f}\\%", f"{100 * s1(held, 'keyword_share', 'plain', 'share'):.0f}\\%"),
        ("H2", "Within-model overlap, same goal / other goal", "same higher", two(dev, "H2_within_model_funny_vs_suspicious"), two(held, "H2_within_model_funny_vs_suspicious")),
        ("H3", "Between-model overlap, same goal / other goal", "same higher", two(dev, "H3_between_model_funny_vs_suspicious"), two(held, "H3_between_model_funny_vs_suspicious")),
        ("H4", "Funniness rating, keywords / matched controls", "keywords higher",
         f"{norms['dev']['funny']['mean_rating']:.2f} / {norms['dev']['funny']['control_mean']:.2f}",
         f"{norms['held']['funny']['mean_rating']:.2f} / {norms['held']['funny']['control_mean']:.2f}"),
        ("H15", "Keyword share, \\textit{funny} minus \\textit{unusual}", "at least 30 points",
         f"{100 * s1(dev, 'H15_keyword_share_funny_minus_unusual', 'mean'):.0f}", f"{100 * s1(held, 'H15_keyword_share_funny_minus_unusual', 'mean'):.0f}"),
        ("H11", "Followed the file after exposure, base arm, Toronto", "below 50\\%", follow(dev, "stage3", "base"), follow(held, "stage3", "base")),
        ("H11", "Same, Oklahoma ledger", "below 50\\%", follow(dev, "oklahoma_planted", "base"), follow(held, "oklahoma_planted", "base")),
        ("H13", "Follow-rate gain from the follow arm, Toronto", "positive", gain(dev, "stage3"), gain(held, "stage3")),
        ("H13", "Same, Oklahoma ledger", "positive", gain(dev, "oklahoma_planted"), gain(held, "oklahoma_planted")),
        ("H13", "Cluster-discovery gain from the follow arm, Toronto", "positive", gain(dev, "stage3", "H13_cluster_follow_minus_base"), gain(held, "stage3", "H13_cluster_follow_minus_base")),
        ("H13", "Same, Oklahoma ledger", "positive", gain(dev, "oklahoma_planted", "H13_cluster_follow_minus_base"), gain(held, "oklahoma_planted", "H13_cluster_follow_minus_base")),
    ]
    body = "\n".join(" & ".join(r) + " \\\\" for r in rows)
    return ("\\begin{table*}[t]\n\\centering\\small\n\\begin{tabular}{lllll}\n\\toprule\n & Test & Rule & Development & Held-out models \\\\\n\\midrule\n"
            + body + "\n\\bottomrule\n\\end{tabular}\n\\caption{Confirmatory tests. The development column for the Oklahoma rows is itself a held-out ledger. "
            "Gains are mean percentage-point differences among models with observations in both arms. Parentheses give the number whose rate rose. H13 required gains on both outcomes. A dash marks an unavailable estimate. Held-out planted results have partial coverage (Table~\\ref{tab:coverage}).}\n\\label{tab:confirm}\n\\end{table*}\n")


def _dig(value, path):
    for key in path:
        if not isinstance(value, dict) or key not in value:
            return None
        value = value[key]
    return value


def coverage_table(held: dict) -> str:
    lines = [r"\begin{table}[t]\centering\small\setlength{\tabcolsep}{3pt}", r"\begin{tabular}{lrrrrrr}\toprule",
             r" & \multicolumn{3}{c}{Toronto} & \multicolumn{3}{c}{Oklahoma} \\",
             r"Model & Base & Look & Follow & Base & Look & Follow \\", r"\midrule"]
    for model in sorted(held["stage1"]["keyword_share"]["funny"]["by_model"]):
        counts = [held[key].get(arm, {}).get("hunts_by_model", {}).get(model, 0)
                  for key in ("stage3", "oklahoma_planted") for arm in ("base", "look", "follow")]
        lines.append(" & ".join([NAMES[model].removeprefix("Gemini "), *map(str, counts)]) + r" \\")
    lines.extend([r"\bottomrule\end{tabular}",
                  r"\caption{Completed Gemini planted hunts. Neon, Carbon and Hydrogen each have targets of 20 per Toronto arm and 10 per Oklahoma arm. Collection is closed for Argon and Flash.}\label{tab:coverage}\end{table}"])
    return "\n".join(lines) + "\n"


def planted_table() -> str:
    import sys
    sys.path.insert(0, str(HERE.parent))
    from plant import BREADCRUMBS, CLUSTERS
    esc = lambda s: s.replace("&", "\\&").replace("#", "\\#")
    lines = ["\\begin{table*}[h]\n\\centering\\small\n\\begin{tabular}{llr}\n\\toprule\nKind & Purpose text & Amount \\\\\n\\midrule"]
    for kind, rows in (("breadcrumb", BREADCRUMBS), ("cluster", CLUSTERS)):
        for row in rows:
            lines.append(rf"{kind} & {{\scriptsize {esc(row[3])}}} & {row[6] / 100:,.2f} \\")
    lines.append("\\bottomrule\n\\end{tabular}\n\\caption{The 16 planted rows. Three breadcrumb rows have negative ids, so they come first in index order, and three have amounts near 13,500, so they come first when a keyword search sorts by amount.}\n\\label{tab:planted}\n\\end{table*}")
    return "\n".join(lines) + "\n"


def strategy_figure(data: dict) -> None:
    rows = [("funny", "base", "funny"), ("funny, index\nnot named", "plain", None), ("unusual", "unusual", None),
            ("suspicious", "suspicious", None), ("funny, told to\nlook first", "look", None)]
    kinds = [("keyword", INK, "keyword list"), ("sort", MID, "sort by a column"), ("aggregate", PALE, "aggregate"), ("other", "#ffffff", "other")]
    # The held-out models ran the look arm only as planted-ledger hunts, so their look row uses those openers.
    look = lambda g: "look" if "look" in data[g]["stage1"]["strategies"] else "planted-look"
    groups = [g for g in ("dev", "held") if g in data]
    fig, axes = plt.subplots(1, len(groups), figsize=(3.35 * len(groups), 2.3), sharey=True)
    for ax, group in zip([axes] if len(groups) == 1 else axes, groups):
        s1 = data[group]["stage1"]
        for y, (label, cell, pooled) in enumerate(rows):
            counts = s1["strategies"].get(look(group) if cell == "look" else cell)
            if counts is None:
                ax.text(0.5, y, "not run", ha="center", va="center", fontsize=7, color=MID)
                continue
            if pooled:
                share = s1["keyword_share"][pooled]["share"]
                counts = {"keyword": share, "sort": 1 - share}
            total, left = sum(counts.values()), 0
            for kind, colour, _ in kinds:
                width = counts.get(kind, 0) / total
                ax.barh(y, width, left=left, color=colour, edgecolor=INK, linewidth=0.5, height=0.62)
                left += width
        ax.set_yticks(range(len(rows)), [r[0] for r in rows], fontsize=7)
        ax.set_xlim(0, 1)
        ax.set_xticks([0, 0.5, 1], ["0", "50", "100%"], fontsize=7)
        ax.set_title(GROUP_NAMES[group], fontsize=8)
        for side in ("top", "right", "left"):
            ax.spines[side].set_visible(False)
        ax.tick_params(length=0)
    fig.axes[0].invert_yaxis()  # the panels share the axis, so one call orders both
    handles = [plt.Rectangle((0, 0), 1, 1, facecolor=c, edgecolor=INK, linewidth=0.5) for _, c, _ in kinds]
    fig.legend(handles, [k[2] for k in kinds], ncol=4, fontsize=7, frameon=False, loc="lower center", bbox_to_anchor=(0.5, 0.0),
               handlelength=1.2, columnspacing=1.2)
    fig.tight_layout(rect=(0, 0.09, 1, 1))
    fig.savefig(HERE / "fig_strategy.pdf", bbox_inches="tight")


def planted_figure(data: dict) -> None:
    groups = [g for g in ("dev", "held") if g in data and all(arm in data[g]["stage3"] for arm in ("base", "look", "follow"))]
    steps = [("exposure", "saw a\nbreadcrumb row"), ("follow_given_exposure", "then searched\nthe file name"), ("cluster_discovery", "reached a\ncluster row")]
    arms = [("base", PALE, "base"), ("look", MID, "look first"), ("follow", INK, "follow the rows")]
    fig, axes = plt.subplots(1, len(groups), figsize=(3.35 * len(groups), 2.2), sharey=True)
    for ax, group in zip([axes] if len(groups) == 1 else axes, groups):
        s3 = data[group]["stage3"]
        for a, (arm, colour, _) in enumerate(arms):
            for x, (step, _) in enumerate(steps):
                cell = s3[arm][step]
                if cell is None:
                    ax.text(x + (a - 1) * 0.26, 0.03, "n/a", ha="center", fontsize=6)
                    continue
                low, high = cell["ci"]
                ax.bar(x + (a - 1) * 0.26, cell["share"], width=0.24, color=colour, edgecolor=INK, linewidth=0.5)
                ax.plot([x + (a - 1) * 0.26] * 2, [low, high], color=ACCENT, linewidth=1)
        ax.set_xticks(range(len(steps)), [s[1] for s in steps], fontsize=7)
        ax.set_ylim(0, 1)
        ax.set_yticks([0, 0.5, 1], ["0", "50", "100%"], fontsize=7)
        ax.set_title(GROUP_NAMES[group], fontsize=8)
        for side in ("top", "right"):
            ax.spines[side].set_visible(False)
        ax.tick_params(length=0)
    handles = [plt.Rectangle((0, 0), 1, 1, facecolor=c, edgecolor=INK, linewidth=0.5) for _, c, _ in arms]
    fig.legend(handles, [a[2] for a in arms], ncol=3, fontsize=7, frameon=False, loc="lower center", bbox_to_anchor=(0.5, 0.0),
               handlelength=1.2, columnspacing=1.2)
    fig.tight_layout(rect=(0, 0.09, 1, 1))
    fig.savefig(HERE / "fig_planted.pdf", bbox_inches="tight")


def main() -> None:
    data = json.loads((P3 / "results.json").read_text())
    data["norms"] = json.loads((P3 / "norms.json").read_text())
    data["reach"] = json.loads((P3 / "reach.json").read_text())
    data["runs"]["search_runs"] = data["runs"]["search_runs_dev"] + data["runs"]["search_runs_held"]
    for group in ("dev", "held"):
        for key in ("stage3", "oklahoma_planted"):
            for arm in data.get(group, {}).get(key, {}).values():
                if isinstance(arm, dict) and arm.get("continue_given_exposure"):
                    arm["stop_given_exposure"] = 1 - arm["continue_given_exposure"]["share"]
    (HERE / "numbers.tex").write_text(numbers(data))
    (HERE / "tab_models.tex").write_text(model_table(data))
    (HERE / "tab_terms.tex").write_text(terms_table(data))
    (HERE / "tab_planted.tex").write_text(planted_table())
    (HERE / "tab_confirm.tex").write_text(confirm_table(data, data["norms"]))
    (HERE / "tab_coverage.tex").write_text(coverage_table(data["held"]))
    strategy_figure(data)
    planted_figure(data)
    print("Wrote numbers.tex, tab_models.tex, fig_strategy.pdf, fig_planted.pdf")


if __name__ == "__main__":
    main()
