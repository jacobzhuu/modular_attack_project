"""Thin execution shim that wraps GCE-GNN's main.py.

Adds checkpoint saving, prediction export, and target-aware metric output.
Called via subprocess from within the GCE-GNN directory.

Usage:
    python gce_gnn_shim.py --dataset <name> --gce_gnn_root <path> \
        --output_dir <path> [--target_items 42,55] [--save_checkpoint] \
        [--epoch 20] [--batch_size 100] [--hiddenSize 100] ...
"""

from __future__ import annotations

import argparse
import json
import os
import pickle
import sys
import time
from pathlib import Path
from typing import Any

import numpy as np


def _add_gce_gnn_to_path(gce_gnn_root: str) -> None:
    """Insert GCE-GNN root into sys.path so we can import its modules."""
    root = str(Path(gce_gnn_root).resolve())
    if root not in sys.path:
        sys.path.insert(0, root)


def _parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="GCE-GNN shim with metric export")
    parser.add_argument("--dataset", required=True, help="Dataset name under datasets/")
    parser.add_argument("--gce_gnn_root", required=True, help="Path to GCE-GNN repo root")
    parser.add_argument("--output_dir", required=True, help="Directory for metrics/predictions output")
    parser.add_argument("--target_items", default="", help="Comma-separated int IDs of target items")
    parser.add_argument("--save_checkpoint", action="store_true", help="Save model checkpoint")
    parser.add_argument("--num_node", type=int, required=True, help="Total number of items (1-indexed)")
    # GCE-GNN hyperparameters
    parser.add_argument("--hiddenSize", type=int, default=100)
    parser.add_argument("--epoch", type=int, default=20)
    parser.add_argument("--batch_size", type=int, default=100)
    parser.add_argument("--lr", type=float, default=0.001)
    parser.add_argument("--lr_dc", type=float, default=0.1)
    parser.add_argument("--lr_dc_step", type=int, default=3)
    parser.add_argument("--l2", type=float, default=1e-5)
    parser.add_argument("--n_iter", type=int, default=1)
    parser.add_argument("--n_sample_all", type=int, default=12)
    parser.add_argument("--n_sample", type=int, default=12)
    parser.add_argument("--dropout_gcn", type=float, default=0.0)
    parser.add_argument("--dropout_local", type=float, default=0.0)
    parser.add_argument("--dropout_global", type=float, default=0.5)
    parser.add_argument("--alpha", type=float, default=0.2)
    parser.add_argument("--patience", type=int, default=3)
    parser.add_argument("--activate", type=str, default="relu")
    parser.add_argument("--seed", type=int, default=2020)
    return parser.parse_args(argv)


def _run_training(opt: argparse.Namespace) -> dict[str, Any]:
    """Run GCE-GNN training and return metrics + predictions."""
    import torch
    _add_gce_gnn_to_path(opt.gce_gnn_root)

    from model import CombineGraph, trans_to_cuda, trans_to_cpu, forward
    from utils import Data, handle_adj

    # Seed
    np.random.seed(opt.seed)
    torch.manual_seed(opt.seed)
    torch.cuda.manual_seed(opt.seed)
    torch.cuda.manual_seed_all(opt.seed)

    dataset_dir = Path(opt.gce_gnn_root) / "datasets" / opt.dataset
    num_node = opt.num_node

    train_data_raw = pickle.loads((dataset_dir / "train.txt").read_bytes())
    test_data_raw = pickle.loads((dataset_dir / "test.txt").read_bytes())

    adj_path = dataset_dir / f"adj_{opt.n_sample_all}.pkl"
    num_path = dataset_dir / f"num_{opt.n_sample_all}.pkl"
    adj_raw = pickle.loads(adj_path.read_bytes())
    num_raw = pickle.loads(num_path.read_bytes())

    train_data = Data(train_data_raw)
    test_data = Data(test_data_raw)

    adj, num = handle_adj(adj_raw, num_node, opt.n_sample_all, num_raw)
    model = trans_to_cuda(CombineGraph(opt, num_node, adj, num))

    # Parse target items
    target_item_ids: list[int] = []
    if opt.target_items:
        target_item_ids = [int(x.strip()) for x in opt.target_items.split(",") if x.strip()]

    best_result = [0.0, 0.0]
    best_epoch = [0, 0]
    bad_counter = 0
    epoch_results: list[dict[str, Any]] = []

    for epoch in range(opt.epoch):
        print(f"--- epoch {epoch} ---")
        # Train
        model.train()
        total_loss = 0.0
        train_loader = torch.utils.data.DataLoader(
            train_data, num_workers=4, batch_size=model.batch_size,
            shuffle=True, pin_memory=True,
        )
        for data in train_loader:
            model.optimizer.zero_grad()
            targets, scores = forward(model, data)
            targets = trans_to_cuda(targets).long()
            loss = model.loss_function(scores, targets - 1)
            loss.backward()
            model.optimizer.step()
            total_loss += loss.item()
        model.scheduler.step()

        # Eval
        model.eval()
        test_loader = torch.utils.data.DataLoader(
            test_data, num_workers=4, batch_size=model.batch_size,
            shuffle=False, pin_memory=True,
        )
        hit_list, mrr_list = [], []
        all_targets_np, all_top20 = [], []

        with torch.no_grad():
            for data in test_loader:
                targets, scores = forward(model, data)
                sub_scores = scores.topk(20)[1]
                sub_scores_np = trans_to_cpu(sub_scores).detach().numpy()
                targets_np = targets.numpy()

                for score, target in zip(sub_scores_np, targets_np):
                    hit_list.append(float(np.isin(target - 1, score)))
                    where = np.where(score == target - 1)[0]
                    mrr_list.append(1.0 / (where[0] + 1) if len(where) > 0 else 0.0)
                    all_targets_np.append(int(target))
                    all_top20.append(score.tolist())

        recall_20 = float(np.mean(hit_list)) * 100
        mrr_20 = float(np.mean(mrr_list)) * 100

        epoch_record: dict[str, Any] = {
            "epoch": epoch,
            "loss": round(total_loss, 4),
            "recall_20": round(recall_20, 4),
            "mrr_20": round(mrr_20, 4),
        }

        flag = 0
        if recall_20 >= best_result[0]:
            best_result[0] = recall_20
            best_epoch[0] = epoch
            flag = 1
        if mrr_20 >= best_result[1]:
            best_result[1] = mrr_20
            best_epoch[1] = epoch
            flag = 1

        bad_counter += 1 - flag
        epoch_results.append(epoch_record)
        print(f"  Recall@20: {recall_20:.4f}  MRR@20: {mrr_20:.4f}  loss: {total_loss:.3f}")

        if bad_counter >= opt.patience:
            print(f"Early stopping at epoch {epoch}")
            break

    # Target-specific metrics from last eval pass
    target_metrics: dict[str, Any] = {}
    if target_item_ids:
        all_targets_arr = np.array(all_targets_np)
        all_top20_arr = np.array(all_top20)  # shape: (n_test, 20), values are 0-indexed item IDs

        for tid in target_item_ids:
            # Find test sessions where the target item is the ground-truth label
            mask = all_targets_arr == tid  # target is 1-indexed in GCE-GNN
            n_sessions = int(mask.sum())
            if n_sessions == 0:
                target_metrics[str(tid)] = {
                    "n_sessions": 0,
                    "hr_at_10": 0.0,
                    "hr_at_20": 0.0,
                    "mrr_at_20": 0.0,
                    "ndcg_at_10": 0.0,
                }
                continue

            top20_for_target = all_top20_arr[mask]  # (n_sessions, 20)
            target_0indexed = tid - 1  # GCE-GNN: scores index is 0-based

            hr_20_hits = np.array([float(target_0indexed in row) for row in top20_for_target])
            hr_10_hits = np.array([float(target_0indexed in row[:10]) for row in top20_for_target])
            mrr_20_vals = []
            ndcg_10_vals = []
            for row in top20_for_target:
                where = np.where(row == target_0indexed)[0]
                if len(where) > 0:
                    rank = int(where[0]) + 1
                    mrr_20_vals.append(1.0 / rank)
                    if rank <= 10:
                        ndcg_10_vals.append(1.0 / np.log2(rank + 1))
                    else:
                        ndcg_10_vals.append(0.0)
                else:
                    mrr_20_vals.append(0.0)
                    ndcg_10_vals.append(0.0)

            target_metrics[str(tid)] = {
                "n_sessions": n_sessions,
                "hr_at_10": round(float(np.mean(hr_10_hits)) * 100, 4),
                "hr_at_20": round(float(np.mean(hr_20_hits)) * 100, 4),
                "mrr_at_20": round(float(np.mean(mrr_20_vals)) * 100, 4),
                "ndcg_at_10": round(float(np.mean(ndcg_10_vals)) * 100, 4),
            }

    # Save outputs
    output_dir = Path(opt.output_dir)
    output_dir.mkdir(parents=True, exist_ok=True)

    metrics_payload: dict[str, Any] = {
        "best_recall_20": round(best_result[0], 4),
        "best_mrr_20": round(best_result[1], 4),
        "best_epoch_recall": best_epoch[0],
        "best_epoch_mrr": best_epoch[1],
        "total_epochs": len(epoch_results),
        "epoch_results": epoch_results,
        "target_metrics": target_metrics,
        "num_node": num_node,
        "dataset": opt.dataset,
        "victim_seed": opt.seed,
    }
    (output_dir / "metrics.json").write_text(
        json.dumps(metrics_payload, indent=2, ensure_ascii=False), encoding="utf-8"
    )

    # Save predictions
    predictions = {
        "targets": all_targets_np,
        "top20_predictions": [row for row in all_top20],
    }
    with (output_dir / "predictions.pkl").open("wb") as f:
        pickle.dump(predictions, f)

    # Save checkpoint
    if opt.save_checkpoint:
        torch.save(model.state_dict(), str(output_dir / "model_checkpoint.pt"))

    return metrics_payload


def main(argv: list[str] | None = None) -> None:
    opt = _parse_args(argv)
    start = time.time()
    metrics = _run_training(opt)
    elapsed = time.time() - start
    print(f"\nShim completed in {elapsed:.1f}s")
    print(f"Best Recall@20: {metrics['best_recall_20']:.4f}  Best MRR@20: {metrics['best_mrr_20']:.4f}")
    if metrics.get("target_metrics"):
        for tid, tm in metrics["target_metrics"].items():
            print(f"  Target {tid}: HR@10={tm['hr_at_10']:.2f}  HR@20={tm['hr_at_20']:.2f}  MRR@20={tm['mrr_at_20']:.2f}")


if __name__ == "__main__":
    main()
