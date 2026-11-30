#!/usr/bin/env python
"""Evaluation script for classifier accuracy"""
import argparse
import asyncio
import json
from pathlib import Path
from typing import Dict, List
from collections import Counter

from sklearn.metrics import classification_report, confusion_matrix, accuracy_score
import pandas as pd

from app.database import init_db
from app.schemas import TicketInput, TicketType, Urgency, ProductArea
from app.services.classifier import get_classifier
from app.utils.logging import setup_logging, get_logger

logger = get_logger(__name__)

# Label lists for consistent ordering
TICKET_TYPES = [t.value for t in TicketType]
URGENCIES = [u.value for u in Urgency]
PRODUCT_AREAS = [p.value for p in ProductArea]


async def load_test_set(filepath: str) -> List[Dict]:
    """Load labeled test set from JSON"""
    with open(filepath) as f:
        data = json.load(f)
    return data


async def evaluate_classifier(test_set: List[Dict], model: str) -> Dict:
    """Run classifier on test set and compute metrics"""
    classifier = get_classifier()

    # Override model for this evaluation
    from app.config import get_settings
    settings = get_settings()
    original_model = settings.CLASSIFIER_MODEL
    settings.CLASSIFIER_MODEL = model

    y_true_type = []
    y_pred_type = []
    y_true_urgency = []
    y_pred_urgency = []
    y_true_area = []
    y_pred_area = []
    confidences = []
    latencies = []

    for i, sample in enumerate(test_set):
        if i % 20 == 0:
            logger.info(f"Progress: {i}/{len(test_set)}")

        ticket = TicketInput(
            ticket_id=sample.get("ticket_id", f"eval_{i}"),
            source=sample.get("source", "eval"),
            subject=sample["subject"],
            body=sample["body"],
            user_email=sample.get("user_email", "eval@example.com"),
            metadata=sample.get("metadata", {}),
        )

        try:
            import time
            start = time.time()
            result = classifier.classify(ticket)
            latency = (time.time() - start) * 1000

            y_true_type.append(sample["expected"]["ticket_type"])
            y_pred_type.append(result.ticket_type.value)
            y_true_urgency.append(sample["expected"]["urgency"])
            y_pred_urgency.append(result.urgency.value)
            y_true_area.append(sample["expected"]["product_area"])
            y_pred_area.append(result.product_area.value)
            confidences.append(result.confidence)
            latencies.append(latency)

        except Exception as e:
            logger.error(f"Classification failed for {ticket.ticket_id}: {e}")
            # Count as error
            y_true_type.append(sample["expected"]["ticket_type"])
            y_pred_type.append("error")
            y_true_urgency.append(sample["expected"]["urgency"])
            y_pred_urgency.append("error")
            y_true_area.append(sample["expected"]["product_area"])
            y_pred_area.append("error")
            confidences.append(0.0)
            latencies.append(0)

    # Restore original model
    settings.CLASSIFIER_MODEL = original_model

    # Compute metrics
    metrics = {
        "ticket_type": {
            "accuracy": accuracy_score(y_true_type, y_pred_type),
            "report": classification_report(y_true_type, y_pred_type, labels=TICKET_TYPES, output_dict=True, zero_division=0),
            "confusion": confusion_matrix(y_true_type, y_pred_type, labels=TICKET_TYPES).tolist(),
        },
        "urgency": {
            "accuracy": accuracy_score(y_true_urgency, y_pred_urgency),
            "report": classification_report(y_true_urgency, y_pred_urgency, labels=URGENCIES, output_dict=True, zero_division=0),
            "confusion": confusion_matrix(y_true_urgency, y_pred_urgency, labels=URGENCIES).tolist(),
        },
        "product_area": {
            "accuracy": accuracy_score(y_true_area, y_pred_area),
            "report": classification_report(y_true_area, y_pred_area, labels=PRODUCT_AREAS, output_dict=True, zero_division=0),
            "confusion": confusion_matrix(y_true_area, y_pred_area, labels=PRODUCT_AREAS).tolist(),
        },
        "confidence": {
            "mean": sum(confidences) / len(confidences) if confidences else 0,
            "median": sorted(confidences)[len(confidences)//2] if confidences else 0,
            "min": min(confidences) if confidences else 0,
            "max": max(confidences) if confidences else 0,
        },
        "latency_ms": {
            "mean": sum(latencies) / len(latencies) if latencies else 0,
            "p50": sorted(latencies)[len(latencies)//2] if latencies else 0,
            "p95": sorted(latencies)[int(len(latencies)*0.95)] if latencies else 0,
            "p99": sorted(latencies)[int(len(latencies)*0.99)] if latencies else 0,
        },
        "total_samples": len(test_set),
    }

    return metrics


def print_metrics(metrics: Dict):
    """Pretty print evaluation metrics"""
    print("\n" + "="*60)
    print("CLASSIFIER EVALUATION RESULTS")
    print("="*60)

    for task in ["ticket_type", "urgency", "product_area"]:
        m = metrics[task]
        print(f"\n--- {task.upper()} ---")
        print(f"Accuracy: {m['accuracy']:.2%}")

        # Per-class metrics
        report = m['report']
        for label in [l for l in report if l not in ('accuracy', 'macro avg', 'weighted avg')]:
            r = report[label]
            print(f"  {label:20s}  P:{r['precision']:.2f}  R:{r['recall']:.2f}  F1:{r['f1-score']:.2f}  Support:{int(r['support'])}")

    print(f"\n--- CONFIDENCE ---")
    c = metrics['confidence']
    print(f"  Mean: {c['mean']:.3f}  Median: {c['median']:.3f}  Range: [{c['min']:.3f}, {c['max']:.3f}]")

    print(f"\n--- LATENCY (ms) ---")
    l = metrics['latency_ms']
    print(f"  Mean: {l['mean']:.0f}  P50: {l['p50']:.0f}  P95: {l['p95']:.0f}  P99: {l['p99']:.0f}")

    print(f"\nTotal samples: {metrics['total_samples']}")


def save_metrics(metrics: Dict, output_path: str):
    """Save metrics to JSON"""
    with open(output_path, 'w') as f:
        json.dump(metrics, f, indent=2)
    print(f"\nMetrics saved to {output_path}")


async def main():
    parser = argparse.ArgumentParser(description="Evaluate ticket classifier")
    parser.add_argument("--test-set", default="tests/fixtures/eval_set.json", help="Path to labeled test set")
    parser.add_argument("--model", default="claude-3-5-haiku-20241022", help="Model to evaluate")
    parser.add_argument("--output", default="eval_results.json", help="Output file for metrics")
    args = parser.parse_args()

    setup_logging("INFO")

    # Load test set
    test_set = await load_test_set(args.test_set)
    print(f"Loaded {len(test_set)} test samples")

    # Evaluate
    metrics = await evaluate_classifier(test_set, args.model)

    # Print and save
    print_metrics(metrics)
    save_metrics(metrics, args.output)


if __name__ == "__main__":
    asyncio.run(main())