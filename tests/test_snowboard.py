"""The snowboard rig (arena/snowboard.py)."""

import dataclasses

import mujoco
import numpy as np
import pytest

from arena.course import compile_course
from arena.manifest import load_event


@pytest.fixture(scope="module")
def event():
    return load_event("snowboard-slalom-green")


@pytest.mark.parametrize("kind", ["flat", "edges", "wheels"])
def test_board_is_welded_at_the_stand_pose(event, kind):
    manifest = dataclasses.replace(event, board=dataclasses.replace(event.board, kind=kind))
    model = compile_course(manifest)
    data = mujoco.MjData(model)
    mujoco.mj_resetDataKeyframe(model, data, model.key("STAND").id)
    mujoco.mj_forward(model, data)
    weld = model.eq("board_weld").id
    rows = (data.efc_type == mujoco.mjtConstraint.mjCNSTR_EQUALITY) & (data.efc_id == weld)
    assert np.abs(data.efc_pos[rows]).max() < 1e-6
    # Nothing touches at the keyframe: the board spawns just clear of the snow.
    assert data.ncon == 0


def test_other_events_are_untouched():
    for event_id in ("sprint-2m", "hill-climb-1m5", "roller-sprint-2m", "sock-heist-6m"):
        manifest = load_event(event_id)
        assert manifest.board is None and manifest.start.heading_deg == 0.0
        model = compile_course(manifest)
        assert mujoco.mj_name2id(model, mujoco.mjtObj.mjOBJ_BODY, "board") < 0


def test_a_walker_that_cannot_ride_the_board_falls_and_is_not_blamed_for_gates():
    """Pollen's walker, asked nothing (vx 0), cannot stand on the board: it falls within the first half
    metre, so the seed is a fall with no time and no gate named (a fall stays a fall)."""
    from arena.assets import ASSET_ROOT
    from arena.policy import load_policy
    from arena.runner import run_once

    manifest = load_event("snowboard-slalom-green")
    walker = load_policy(ASSET_ROOT / "policies" / "BEST_alpha_walking.onnx")
    out = run_once(manifest, walker, 2, command=manifest.command_at(0.0))
    assert out.status == "fall" and out.time_s is None and out.clock_s is None
    assert out.progress_m < 1.0 and out.missed_gate is None


def test_gates_take_no_penalty_any_more(tmp_path):
    from arena.manifest import EVENTS_DIR, ManifestError, load_manifest

    text = (EVENTS_DIR / "snowboard-slalom-green.toml").read_text().replace('style     = "gs"', 'style     = "gs"\npenalty_s = 5.0')
    path = tmp_path / "slalom-x.toml"
    path.write_text(text)
    with pytest.raises(ManifestError, match="unknown keys"):
        load_manifest(path)
