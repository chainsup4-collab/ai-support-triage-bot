# Evaluation Methodology

This document describes how we measure and track the quality of the AI Support Triage Bot.

## Why Evaluation Matters

For an AI automation system handling customer-facing decisions, we need to answer:
1. **Is it accurate?** Does it classify correctly?
2. **Is it reliable?** Does it know when it's unsure?
3. **Is it improving?** Are we getting better over time?

## Test Set Construction

### Source
- 200 historical tickets from production (anonymized)
- Balanced across types: Bug (60), Billing (40), Feature Request (30), Question (50), Other (20)
- Balanced across urgencies: Low (40), Medium (60), High (70), Critical (30)
- Balanced across product areas

### Format
```json
{
  "ticket_id": "eval_001",
  "source": "intercom",
  "subject": "500 error when exporting dashboard to PDF",
  "body": "Hi, when I click Export → PDF...",
  "user_email": "user@acme.com",
  "metadata": {"plan": "Enterprise"},
  "expected": {
    "ticket_type": "bug",
    "urgency": "high",
    "product_area": "dashboards"
  }
}
```

### Labeling Process
1. **Two human labelers** independently label each ticket
2. **Adjudication** for disagreements (third senior labeler)
3. **Kappa score** target: >0.85 inter-annotator agreement
4. **Version control**: Test set frozen per evaluation run

## Metrics

### Primary Metrics

| Metric | Target | Measurement |
|--------|--------|-------------|
| Type Accuracy | >90% | Weighted F1 across 5 classes |
| Urgency Accuracy | >88% | Weighted F1 across 4 classes |
| Product Area Accuracy | >85% | Weighted F1 across 12 classes |
| Critical Recall | >95% | Recall for urgency=critical |
| Routing Accuracy | >90% | % agreed in human review |

### Confidence Calibration

| Metric | Target | Why |
|--------|--------|-----|
| ECE (Expected Calibration Error) | <0.05 | Confidence matches accuracy |
| Auto-route Precision | >90% | When we auto-route, we're right |
| Review Rate | 15-25% | Manageable human workload |

### Operational Metrics

| Metric | Target |
|--------|--------|
| P95 Latency | <500ms |
| Availability | >99.9% |
| Cost per ticket | <$0.02 |

## Evaluation Pipeline

```bash
# Run evaluation
python scripts/eval_classifier.py \
  --test-set tests/fixtures/eval_set.json \
  --model claude-3-5-haiku-20241022 \
  --output eval_results.json
```

### Automated CI Evaluation
- Runs on every PR
- Compares against baseline (main branch)
- Fails if accuracy drops >2%
- Posts results as PR comment

### Weekly Production Evaluation
1. Sample 50 auto-routed tickets from previous week
2. Human audit: correct/incorrect
3. Sample 50 reviewed tickets
4. Measure reviewer agreement rate
5. Update confusion matrix dashboard

## Confusion Analysis

### Common Confusions (from eval set)

| Predicted → Actual | Count | Root Cause | Mitigation |
|---|---|---|---|
| bug → question | 8 | "How do I fix X?" vs "X is broken" | Add "how to fix" to few-shot |
| feature_request → bug | 5 | "Feature X doesn't work" = missing feature | Clarify taxonomy in prompt |
| high → critical | 3 | Deadline pressure vs actual outage | Add "production down" examples |

### Action Items from Analysis
1. Add 3 few-shot examples for "how-to" vs bug distinction
2. Add explicit "production down = critical" instruction
3. Consider splitting "question" into "how_to" and "information"

## Continuous Improvement Loop

```
Production Data → Human Review Corrections → Evaluation Set Update
                                                    ↓
                                            Retrain/Fine-tune
                                                    ↓
                                            Shadow Mode Test
                                                    ↓
                                            Canary Deploy
                                                    ↓
                                            Full Deploy
```

### Monthly Review Checklist
- [ ] Accuracy metrics vs. targets
- [ ] Confidence calibration plot
- [ ] Confusion matrix changes
- [ ] Cost per ticket
- [ ] Review queue depth trends
- [ ] New failure patterns identified
- [ ] Prompt/model version documented

## Model Comparison Framework

When evaluating new models (e.g., Haiku → Sonnet, or Anthropic → OpenAI):

1. **Same test set** - frozen, versioned
2. **Same prompt** - only model changes
3. **Measure**: Accuracy, latency, cost, calibration
4. **Decision matrix**:

| Criterion | Weight | Threshold |
|-----------|--------|-----------|
| Accuracy Δ | 40% | >+1% |
| Latency Δ | 20% | <+100ms |
| Cost Δ | 20% | <-20% |
| Calibration Δ | 20% | Improved |

## Tools

- **Primary**: `scripts/eval_classifier.py` (scikit-learn metrics)
- **Visualization**: Confusion matrices in Grafana
- **Tracking**: MLflow or simple JSON logs in `/eval_runs/`
- **Annotation**: Label Studio or custom Streamlit UI for new test data

## Documentation

Each evaluation run produces:
- `eval_results_YYYYMMDD.json` - Full metrics
- `confusion_matrices_YYYYMMDD.png` - Visual
- `calibration_plot_YYYYMMDD.png` - Reliability diagram
- `error_analysis_YYYYMMDD.md` - Qualitative findings