"""Victim gateways layered on top of extracted adapter wrappers."""

from victims.glocim_direct_victim_gateway import (
    evaluate_glocim_direct_runtime_on_graphs,
    run_adressa_glocim_direct_runtime_smoke,
)
from victims.glocim_victim_gateway import (
    evaluate_glocim_gateway_on_graphs,
    run_adressa_glocim_calibrated_block_report,
    run_adressa_glocim_operating_point_sweep_report,
    run_adressa_glocim_per_target_breakdown_report,
    run_adressa_glocim_proxy_supplementary_block,
    run_adressa_glocim_proxy_calibration_report,
    run_adressa_glocim_stage1_evaluation,
    run_adressa_glocim_stage2_fixedpoint_report,
    run_adressa_glocim_same_target_rows_report,
)

__all__ = [
    "evaluate_glocim_direct_runtime_on_graphs",
    "run_adressa_glocim_direct_runtime_smoke",
    "evaluate_glocim_gateway_on_graphs",
    "run_adressa_glocim_calibrated_block_report",
    "run_adressa_glocim_operating_point_sweep_report",
    "run_adressa_glocim_per_target_breakdown_report",
    "run_adressa_glocim_proxy_supplementary_block",
    "run_adressa_glocim_proxy_calibration_report",
    "run_adressa_glocim_stage1_evaluation",
    "run_adressa_glocim_stage2_fixedpoint_report",
    "run_adressa_glocim_same_target_rows_report",
]
