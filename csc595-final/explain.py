"""Step 4: plain-text explanation from findings. No model, no decisions."""


def explain(findings, checks_run=None):
    hit = {f["rule_id"] for f in findings}
    clear = [r for r in (checks_run or []) if r not in hit]
    if not findings:
        text = "No findings for this question in the loaded file."
    else:
        lines = [f"{len(findings)} finding(s). These are observations for a person to review."]
        for f in findings:
            lines.append(f"- {f['rule_id']} | {f['record_id']} | {f['description']} "
                         f"(rule: {f['threshold']})")
        text = "\n".join(lines)
    if clear:
        text += "\nChecks run with no findings: " + ", ".join(clear) + "."
    return text
