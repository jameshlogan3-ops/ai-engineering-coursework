"""Step 4: plain-text explanation from findings. No model, no decisions."""


def explain(findings):
    if not findings:
        return "No findings for this question in the loaded file."
    lines = [f"{len(findings)} finding(s). These are observations for a person to review."]
    for f in findings:
        lines.append(f"- {f['rule_id']} | {f['record_id']} | {f['description']} "
                     f"(rule: {f['threshold']})")
    return "\n".join(lines)
