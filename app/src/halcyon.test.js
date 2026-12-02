import { describe, expect, it } from "vitest";
import { flightPose, terrainHeight } from "./halcyon.js";

const slope = (-4.5 * Math.PI) / 180;
const chase = { position: [-1.1, 0.4, 0], target: [0, 0.12, 0] };

describe("Halcyon Peak", () => {
  it("lays the snow just under a downhill course, falling with it", () => {
    for (const x of [0, 3, 6.5]) expect(terrainHeight(x, 0, 6.5, slope)).toBeCloseTo(x * Math.tan(slope) - 0.012, 6);
  });

  it("stands the mountain uphill of the start, its summit the skyline's", () => {
    expect(terrainHeight(-170, -164, 6.5, slope)).toBeGreaterThan(100);
    expect(terrainHeight(-170, -164, 6.5, slope)).toBeGreaterThan(terrainHeight(-170, 40, 6.5, slope));
  });

  it("flies in from high over the valley and lands exactly on the chase", () => {
    const first = flightPose(chase, 0, 6.5, slope);
    expect(first.position).toEqual([260, 95, 150]);
    expect(first.target[0]).toBeLessThan(-100); // looking at the peak
    const last = flightPose(chase, 1, 6.5, slope);
    last.position.forEach((v, i) => expect(v).toBeCloseTo(chase.position[i], 9));
    last.target.forEach((v, i) => expect(v).toBeCloseTo(chase.target[i], 9));
  });

  it("keeps the helicopter above the snow all the way in", () => {
    for (let k = 0; k <= 100; k += 1) {
      const [x, y, z] = flightPose(chase, k / 100, 6.5, slope).position;
      expect(y).toBeGreaterThan(terrainHeight(x, z, 6.5, slope) + 0.2);
    }
  });
});
