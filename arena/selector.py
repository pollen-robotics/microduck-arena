"""Tidy Up's reference duck: a walk and a ground pick in one ONNX, a flag choosing between them.

A microduck runs one network at a time and its daemon switches between them (robotd's `route`: the
ground pick while a pick runs, the gait otherwise). The Arena runs one ONNX per duck, so the reference
duck carries both and its command says which: `body[5]`, the body's yaw (obs[60]), is the flag. Above
FLAG_ON, the ground pick; otherwise the walk. Neither network uses that slot: velstand tracks only the
body's height, roll and pitch, its x, y and yaw kept inside a tiny "alive" range in training, and the
ground pick is fed its body zeroed, as robotd feeds it. The selector zeroes the slot before either
network sees the observation, so each sees what it was trained on; its output is the chosen network's
action, untouched.

`build(walk, pick, out)` makes it from the two networks: the reference duck's are Pollen's `velstand.onnx`
as published (huggingface.co/pollen-robotics/microduck-policies@236d1835, Apache-2.0) and
`tidy_floor_pick.onnx`, that release's `alpha_ground_pick.onnx` fine-tuned to reach the floor
(arena/assets/PROVENANCE.md). A participant's single network can read the same flag and do both itself.

    python -m arena.selector WALK.onnx PICK.onnx OUT.onnx
"""

import hashlib
import sys
from pathlib import Path

import numpy as np
import onnx
from onnx import TensorProto, helper, numpy_helper

from .constants import NUM_JOINTS, OBS_SIZE

FLAG = 60  # the observation's index of the command's body yaw, body[5]
FLAG_ON = 0.5  # above this, the ground pick runs
SOURCE = "huggingface.co/pollen-robotics/microduck-policies@236d1835b03a (Apache-2.0)"


def _embedded(model: onnx.ModelProto, prefix: str, obs: str) -> tuple[list, list, str]:
    """`model`'s nodes and initializers, every name prefixed, reading `obs` for its input: and its output's
    new name."""
    graph = model.graph
    if len(graph.input) != 1 or len(graph.output) != 1:
        raise ValueError(f"{prefix}: expected one input and one output")
    rename = {init.name: prefix + init.name for init in graph.initializer}
    for node in graph.node:
        rename.update({out: prefix + out for out in node.output if out})
    rename[graph.input[0].name] = obs
    nodes = []
    for node in graph.node:
        if any(attr.type in (onnx.AttributeProto.GRAPH, onnx.AttributeProto.GRAPHS) for attr in node.attribute):
            raise ValueError(f"{prefix}: control flow is not supported")
        copy = onnx.NodeProto()
        copy.CopyFrom(node)
        copy.name = prefix + (node.name or node.op_type)
        copy.input[:] = [rename.get(name, name) if name else name for name in node.input]
        copy.output[:] = [rename.get(name, name) for name in node.output]
        nodes.append(copy)
    inits = []
    for init in graph.initializer:
        copy = onnx.TensorProto()
        copy.CopyFrom(init)
        copy.name = rename[init.name]
        inits.append(copy)
    return nodes, inits, rename[graph.output[0].name]


def build(walk_path: Path, pick_path: Path, out_path: Path) -> None:
    """Write the selector of `walk_path` and `pick_path` to `out_path`."""
    walk, pick = onnx.load(str(walk_path)), onnx.load(str(pick_path))
    walk_nodes, walk_inits, walk_out = _embedded(walk, "walk/", "select/obs")
    pick_nodes, pick_inits, pick_out = _embedded(pick, "pick/", "select/obs")
    mask = np.ones((1, OBS_SIZE), dtype=np.float32)
    mask[0, FLAG] = 0.0
    consts = [
        numpy_helper.from_array(mask, "select/mask"),
        numpy_helper.from_array(np.array([FLAG], dtype=np.int64), "select/starts"),
        numpy_helper.from_array(np.array([FLAG + 1], dtype=np.int64), "select/ends"),
        numpy_helper.from_array(np.array([1], dtype=np.int64), "select/axes"),
        numpy_helper.from_array(np.array(FLAG_ON, dtype=np.float32), "select/on"),
    ]
    nodes = [
        helper.make_node("Mul", ["obs", "select/mask"], ["select/obs"], name="select/zero_flag"),
        helper.make_node("Slice", ["obs", "select/starts", "select/ends", "select/axes"], ["select/flag"],
                         name="select/flag"),
        helper.make_node("Greater", ["select/flag", "select/on"], ["select/is_pick"], name="select/is_pick"),
        *walk_nodes,
        *pick_nodes,
        helper.make_node("Where", ["select/is_pick", pick_out, walk_out], ["actions"], name="select/route"),
    ]
    graph = helper.make_graph(
        nodes, "tidy_duck",
        [helper.make_tensor_value_info("obs", TensorProto.FLOAT, [1, OBS_SIZE])],
        [helper.make_tensor_value_info("actions", TensorProto.FLOAT, [1, NUM_JOINTS])],
        initializer=consts + walk_inits + pick_inits,
    )
    opset = max(o.version for o in walk.opset_import if o.domain in ("", "ai.onnx"))
    model = helper.make_model(graph, opset_imports=[helper.make_opsetid("", opset)],
                              producer_name="microduck-arena tidy-up selector")
    model.ir_version = walk.ir_version
    meta = {p.key: p.value for p in walk.metadata_props}
    meta.update({
        "selector": f"obs[{FLAG}] (command body yaw) > {FLAG_ON}: ground pick; else walk; obs[{FLAG}] zeroed for both",
        "walk": f"{Path(walk_path).name} sha256 {hashlib.sha256(Path(walk_path).read_bytes()).hexdigest()}",
        "pick": f"{Path(pick_path).name} sha256 {hashlib.sha256(Path(pick_path).read_bytes()).hexdigest()}",
        "source": SOURCE,
    })
    onnx.helper.set_model_props(model, meta)
    onnx.checker.check_model(model)
    onnx.save(model, str(out_path))


if __name__ == "__main__":
    if len(sys.argv) != 4:
        sys.exit("usage: python -m arena.selector WALK.onnx PICK.onnx OUT.onnx")
    build(Path(sys.argv[1]), Path(sys.argv[2]), Path(sys.argv[3]))
