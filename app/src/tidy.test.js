import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { buildRows, renderBoard } from "./board.js";
import { podium } from "./boardsheet.js";
import { replayLane, pageCamera } from "./cast.js";
import { formatEventFacts, formatScore, isRoom } from "./format.js";
import { flipScore, replayLine, seedText, verdict } from "./run.js";
import {
  POSE_WIDTH, buildRoom, openingTrack, putAway, roomLegend, roomSide, tally, thingsAt, thingsTrack, thingsWidth, tidiedAt,
} from "./tidy.js";
import { chaseAlong } from "./viewer.js";

// The shape of the server's room summary (arena/web/routes_read.py, arena/tidy.py served), cut down.
const EVENT = {
  id: "tidy-up",
  course: "room",
  rig: "legs",
  metric: "mean_tidy_points",
  time_limit_s: 180,
  size_m: [2.4, 2.4],
  back_m: 0.3,
  sweep_lo: 0.15,
  sweep_hi: 0.6,
  sweep_count: 10,
  clip: { camera: { kind: "chase", back: 0.9, track: true } },
  walls: [{ name: "wall_back", pos: [-0.325, 0, 0.075], half: [0.025, 1.25, 0.075] }],
  room: {
    places: [
      { name: "toybox", title: "the toy box", kind: "bin", model: "toybox", centre: [1.97, 0.04], half: [0.12, 0.12],
        height: 0.08, wall: 0.008, rgba: [0.9, 0.36, 0.18, 1],
        boxes: [{ name: "bottom", pos: [1.97, 0.04, 0.002], half: [0.11, 0.11, 0.002], quat: [1, 0, 0, 0] }] },
      { name: "tray", title: "the phone tray", kind: "bin", model: "tray", centre: [0.95, 1.1], half: [0.09, 0.07],
        height: 0.03, wall: 0.006, rgba: [0.67, 0.11, 0, 1],
        boxes: [{ name: "bottom", pos: [0.95, 1.1, 0.002], half: [0.09, 0.07, 0.002], quat: [1, 0, 0, 0] }] },
    ],
    furniture: [
      { name: "ballstand", kind: "stand", centre: [1.4, 0.42], height: 0.12, facing: 0, rgba: [0.62, 0.45, 0.28, 1],
        geoms: [{ name: "post", kind: "cylinder", pos: [1.4, 0.42, 0.059], size: [0.0035, 0.059], quat: [1, 0, 0, 0] },
          { name: "bead_0", kind: "sphere", pos: [1.406, 0.42, 0.12], size: [0.002], quat: [1, 0, 0, 0] }] },
    ],
    marks: [
      { name: "arrow_0_l", pos: [0.95, -0.1, 0.0008], half: [0.006, 0.0275, 0.0008], quat: [0.94, 0, 0, 0.34], rgba: [0, 0.34, 0.17, 1] },
    ],
    things: [
      { name: "ball", place: "toybox", model: "ball", points: 10, shapes: [{ kind: "sphere", size: [0.011], pos: [0, 0, 0], quat: [1, 0, 0, 0], rgba: [0.87, 0.78, 0.05, 1] }] },
      { name: "phone", place: "tray", model: "phone", points: 30, shapes: [{ kind: "box", size: [0.006, 0.0105, 0.02335], pos: [0, 0, 0], quat: [1, 0, 0, 0], rgba: [0.67, 0.11, 0, 1] }] },
    ],
    mouth: { closed: -0.0873, open: 0.5236, hinge: [0.0034, 0, -0.018] },
  },
};

/** A things track of `frames` frames for two things, thing k at x = 10 * f + k. */
function track(frames) {
  const values = new Float32Array(frames * thingsWidth(2));
  for (let f = 0; f < frames; f++) {
    for (let k = 0; k < 2; k++) {
      values.set([10 * f + k, 0, 0.04, 1, 0, 0, 0], f * thingsWidth(2) + k * POSE_WIDTH);
    }
  }
  return values;
}

describe("a room's things", () => {
  // The places' plates and the things' prints paint on a canvas, which jsdom has none of: a context
  // whose every call answers, its text 10 px wide.
  beforeEach(() => {
    const tolerant = new Proxy({}, { get: (target, key) => (key === "width" ? 10 : () => tolerant) });
    vi.spyOn(HTMLCanvasElement.prototype, "getContext").mockReturnValue(new Proxy({}, { get: (ctx, key) => ctx[key] ?? (() => tolerant) }));
  });
  afterEach(() => vi.restoreAllMocks());

  it("reads one frame of every thing's pose", () => {
    const frame = thingsAt(track(3), 2, 2);
    expect(frame.length).toBe(2 * POSE_WIDTH);
    expect([frame[0], frame[POSE_WIDTH]]).toEqual([20, 21]);
  });

  it("leads its things in from the settle as a tug leads its string in", () => {
    const led = thingsTrack({ settle: track(2), trace: track(3) }, 1, 2);
    // The settle's last frame, then the three timed ones.
    expect(led.length).toBe(4 * thingsWidth(2));
    expect(thingsAt(led, 0, 2)[0]).toBe(10);
    expect(thingsAt(led, 1, 2)[0]).toBe(0);
  });

  it("counts a thing put away from its frame on, after the lead-in, until it leaves its place", () => {
    // The ball put away on frame 5, out of its place on frame 9, put away again on frame 12.
    const away = [[0, 5, 9], [0, 12, -1]];
    expect([5, 6, 9, 10, 12, 13, 1000].map((f) => putAway(away, 0, f, 1))).toEqual([false, true, true, false, false, true, true]);
    expect(putAway(away, 1, 1000, 0)).toBe(false);
    expect([tidiedAt(away, 8, 0), tidiedAt(away, 10, 0)]).toEqual([1, 0]);
  });

  it("builds the served places and things, and poses each thing where its frame says", () => {
    const room = buildRoom(EVENT, { away: [[0, 1, -1]] });
    expect(room.nodes.map((node) => node.name)).toEqual(["thing/ball", "thing/phone"]);
    room.pose(track(3), 2);
    expect(room.nodes[1].position.x).toBe(21);
    expect(room.nodes[0].visible).toBe(true);
    room.dispose();
  });

  it("draws the furniture the things wait on, geom for geom, and the arrows painted on the floor, as served", () => {
    const room = buildRoom(EVENT);
    const named = (name) => room.group.children.find((node) => node.name === name);
    const stand = named("furniture/ballstand");
    expect(stand.children.length).toBe(2);
    expect(stand.children[0].position.z).toBeCloseTo(0.059);
    expect(stand.children[1].position.x).toBeCloseTo(1.406);
    expect(named("place/toybox").position.x).toBeCloseTo(1.97);
    const arrow = named("mark/arrow_0_l");
    expect(arrow.quaternion.w).toBeCloseTo(0.94);
    expect(arrow.material.color.g).toBeGreaterThan(arrow.material.color.r);  // its own green
    room.dispose();
  });

  it("leads its duck's mouth in from the settle as it leads its things", () => {
    const opening = openingTrack({ settle: Float32Array.of(0.1, 0.2), trace: Float32Array.of(0.3, 0.4, 0.5) }, 1);
    expect(Array.from(opening)).toEqual([0.2, 0.3, 0.4, 0.5].map(Math.fround));
  });

  it("hides its things when it has none to play", () => {
    const room = buildRoom(EVENT);
    expect(room.nodes.every((node) => !node.visible)).toBe(true);
    room.dispose();
  });
});

describe("a room's legend", () => {
  // The ball put away on frame 2 and out of its place on frame 6; the phone put away on frame 4, for good.
  const away = [[0, 2, 6], [1, 4, -1]];

  it("adds up the points of the things that lie put away", () => {
    expect([0, 3, 5, 7].map((f) => tally(EVENT.room.things, away, f, 1).total)).toEqual([0, 10, 40, 30]);
    expect(tally(EVENT.room.things, away, 5, 1).rows).toEqual([
      { name: "ball", points: 10, away: true }, { name: "phone", points: 30, away: true }]);
  });

  it("lists each thing with its points, ticked while it lies put away and unticked once it leaves, and the total", () => {
    const legend = roomLegend(EVENT, { away, lead: 1 });
    const lines = [...legend.element.querySelectorAll("li")];
    expect(lines.map((line) => [line.querySelector("span:not([aria-hidden])").textContent, line.querySelector("b").textContent]))
      .toEqual([["ball", "10"], ["phone", "30"]]);
    const shown = (f) => {
      legend.update(f);
      return [lines.map((line) => line.classList.contains("away")), legend.element.querySelector(".room-legend__total b").textContent];
    };
    expect(shown(0)).toEqual([[false, false], "0"]);
    expect(shown(5)).toEqual([[true, true], "40"]);
    expect(shown(7)).toEqual([[false, true], "30"]);
  });
});

describe("a room's chase", () => {
  /** A duck's trace whose trunk x is `x(f)` at frame f. */
  const walked = (frames, x) => {
    const trace = new Float32Array(frames * 21);
    for (let f = 0; f < frames; f++) trace[f * 21] = x(f);
    return trace;
  };

  it("follows its duck along x, smoothed over its stride", () => {
    expect(chaseAlong(walked(400, () => 1.5), 3)).toBeCloseTo(1.5);
    // Swaying a centimetre either side every frame, the duck is followed at its middle.
    expect(chaseAlong(walked(400, (f) => 1.0 + (f % 2 ? 0.01 : -0.01)), 4)).toBeCloseTo(1.0, 2);
    // Walking steadily, the window is centred on where it is now.
    expect(chaseAlong(walked(400, (f) => 0.01 * f), 4)).toBeCloseTo(2.0, 2);
  });

  it("stands on the room's side of its duck, panning across rather than cutting", () => {
    // In three.js z, -y: the +y half and the middle keep the side the clip names ...
    expect(roomSide(-0.8)).toBe(1);
    expect(roomSide(0)).toBe(1);
    // ... by the shoe bench, in the -y half, the camera stands on the other side, inside the room ...
    expect(roomSide(0.8)).toBe(-1);
    // ... and between, it pans through straight ahead.
    expect(roomSide(0.3)).toBeCloseTo(0);
    const steps = Array.from({ length: 61 }, (_, k) => roomSide(-0.3 + 0.02 * k));
    expect(Math.max(...steps.slice(1).map((side, k) => Math.abs(side - steps[k])))).toBeLessThan(0.1);
  });
});

describe("a room on the pages", () => {
  it("is a room, filmed by its own camera, and plays its things beside its duck", () => {
    expect(isRoom(EVENT)).toBe(true);
    expect(pageCamera(EVENT)).toBe(EVENT.clip.camera);
    const things = { settle: new Float32Array(0), trace: track(2), tidied: [0, -1] };
    const lane = replayLane(EVENT, [], [new Float32Array(21)], { runId: "r" }, things);
    expect(lane.things).toBe(things);
  });

  it("scores a room in points whatever it tidied: a partial tidy-up is no DNF", () => {
    expect(formatScore(18.4828, { finished: 0, metric: "mean_tidy_points" })).toBe("18.48 pts");
    expect(flipScore({ event: EVENT, seeds_finished: 0, score: 18.4828 })).toBe("18.48");
    expect(flipScore({ event: EVENT, seeds_finished: 0, score: 18.4828 }, { veiled: true })).toBe("00.00");
  });

  it("stamps a room's run with the things its seeds put away, and keeps its guide's speed", () => {
    const run = { event: EVENT, seeds_finished: 0, seeds_total: 5, command_vx: 0.15, trace_seed: 3,
      per_seed: [{ tidied: 1 }, { tidied: 1 }, { tidied: 0 }, { tidied: 1 }, { tidied: 1 }] };
    expect(verdict(run)).toEqual({ label: "score · pts", stamp: "PUT AWAY 4/25" });
    expect(replayLine(run)).toBe("0.15 m/s · replay: seed 3, the median tidy-up");
  });

  it("opens its board on the rows that scored, whatever they tidied, as a race opens on its finishers", () => {
    const rows = [{ run_id: "a", rank: 1, user: "ann", policy_name: "p", score: 18.4828, seeds_finished: 0, seeds_total: 5, command_vx: 0.15 }];
    expect(podium(rows, "mean_tidy_points")).toEqual(["a"]);
    expect(podium(rows)).toEqual([]);
    expect(buildRows(rows, { metric: "mean_tidy_points" })[0]).toMatchObject({ score: "18.48 pts", speed: "0.15", dnf: false });
  });

  it("heads its board's score column with the score, not a time", () => {
    const container = document.createElement("div");
    const rows = [{ run_id: "a", rank: 1, user: "ann", policy_name: "p", score: 18.4828, seeds_finished: 0, seeds_total: 5, command_vx: 0.15 }];
    renderBoard(container, { event: EVENT, rows });
    expect(container.querySelector("th.time").textContent).toBe("score");
    expect(container.querySelector("td.time").textContent).toBe("18.48 pts");
  });

  it("says what a seed scored and how many things it ended with put away", () => {
    expect(seedText({ seed: 1, status: "timeout", time_s: null, tidied: 2, points: 50, points_at_s: 97.5 }))
      .toBe("50 pts · 2/5 put away · timeout");
    expect(seedText({ seed: 2, status: "finish", time_s: 97.5, tidied: 5, points: 150, points_at_s: 97.5 }))
      .toBe("150 pts · 5/5 put away · 97.500s");
  });

  it("describes the room, its things and its guide's sweep", () => {
    expect(formatEventFacts(EVENT).map((fact) => fact.value)).toEqual([
      "2.4 × 2.4 m, 2 things", "up to 180 s", "legs", "0.15–0.60 m/s · 10"]);
  });
});
