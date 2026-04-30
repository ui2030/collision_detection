"""Pair every vehicle-class object with every person within a search radius
and compute distance, closing speed, time-to-collision and bearing.

Reads outputs/trajectories.csv, writes outputs/vehicle_person_pairs.csv.
Vehicle types covered: Forklift, Transporter, NovaCarter, FourierGR1T2, AgilityDigit.
Stationary vehicles (Forklift) still appear; they just have NaN closing_speed/ttc.
"""
from __future__ import annotations

from pathlib import Path

import numpy as np
import pandas as pd

TRAJ_PATH = Path("./outputs/trajectories.csv")
OUT_PATH = Path("./outputs/vehicle_person_pairs.csv")
VEHICLE_TYPES = {"Forklift", "Transporter", "NovaCarter", "FourierGR1T2", "AgilityDigit"}
RADIUS_M = 15.0


def process_scene(df_scene: pd.DataFrame) -> pd.DataFrame:
    veh = df_scene[df_scene.object_type.isin(VEHICLE_TYPES)]
    ped = df_scene[df_scene.object_type == "Person"]
    if veh.empty or ped.empty:
        return pd.DataFrame()

    veh = veh.rename(columns={
        "object_id": "veh_id", "object_type": "veh_type",
        "x": "veh_x", "y": "veh_y", "yaw": "veh_yaw",
        "vx": "veh_vx", "vy": "veh_vy", "speed": "veh_speed",
        "x_future": "veh_x_future", "y_future": "veh_y_future",
    })[["scene","frame_id","veh_id","veh_type","veh_x","veh_y","veh_yaw",
        "veh_vx","veh_vy","veh_speed","veh_x_future","veh_y_future"]]
    ped = ped.rename(columns={
        "object_id": "ps_id",
        "x": "ps_x", "y": "ps_y",
        "vx": "ps_vx", "vy": "ps_vy", "speed": "ps_speed",
        "x_future": "ps_x_future", "y_future": "ps_y_future",
    })[["scene","frame_id","ps_id","ps_x","ps_y",
        "ps_vx","ps_vy","ps_speed","ps_x_future","ps_y_future"]]

    merged = veh.merge(ped, on=["scene","frame_id"])
    merged["dx"] = merged.ps_x - merged.veh_x
    merged["dy"] = merged.ps_y - merged.veh_y
    merged["distance"] = np.hypot(merged.dx, merged.dy)
    merged = merged[merged.distance <= RADIUS_M].copy()
    if merged.empty:
        return merged

    veh_vx = merged.veh_vx.fillna(0.0)
    veh_vy = merged.veh_vy.fillna(0.0)
    ps_vx = merged.ps_vx.fillna(0.0)
    ps_vy = merged.ps_vy.fillna(0.0)
    merged["rel_vx"] = ps_vx - veh_vx
    merged["rel_vy"] = ps_vy - veh_vy
    safe_dist = merged.distance.replace(0, np.nan)
    merged["closing_speed"] = -(merged.dx * merged.rel_vx + merged.dy * merged.rel_vy) / safe_dist
    with np.errstate(divide="ignore", invalid="ignore"):
        ttc = merged.distance / merged.closing_speed
    merged["ttc_seconds"] = np.where(merged.closing_speed > 0, ttc, np.nan)
    merged["bearing_rad"] = np.arctan2(merged.dy, merged.dx) - merged.veh_yaw
    merged["veh_moving"] = merged.veh_speed.fillna(0.0) >= 0.3
    return merged


def main() -> None:
    print(f"reading {TRAJ_PATH} ...")
    df = pd.read_csv(TRAJ_PATH)
    print(f"  {len(df):,} rows, {df.scene.nunique()} scenes")

    chunks = []
    for scene, df_scene in df.groupby("scene", sort=True):
        out = process_scene(df_scene)
        if out.empty:
            print(f"  {scene}: no vehicle-person pairs in range")
            continue
        moving = int(out.veh_moving.sum())
        print(f"  {scene}: {len(out):,} pairs ({moving:,} with moving vehicle)")
        chunks.append(out)

    if not chunks:
        raise SystemExit("No pairs produced.")
    pairs = pd.concat(chunks, ignore_index=True)
    OUT_PATH.parent.mkdir(parents=True, exist_ok=True)
    pairs.to_csv(OUT_PATH, index=False)
    print(f"\n{OUT_PATH}: {len(pairs):,} rows")
    print("\nBy vehicle type:")
    print(pairs.groupby("veh_type")["distance"].describe()[["count","min","mean"]].round(2))


if __name__ == "__main__":
    main()
