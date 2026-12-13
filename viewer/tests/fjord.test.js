import assert from "node:assert/strict";
import test from "node:test";
import { Vector3 } from "three";
import { createWorld } from "../world.js";
import { SEA } from "../fjord.js";
import { Player } from "../player.js";

test("the route from the stone circle to the edge of the fjord stays walkable", () => {
  const world = createWorld();
  const player = { world, collide: Player.prototype.collide };
  const position = new Vector3();
  assert.ok(world.height(0, 0) > SEA);
  for (let frame = 0; frame < 360; frame++) {
    world.update(frame / 60);
    position.z += 0.1;
    player.collide(position);
    const y = world.height(position.x, position.z);
    assert.ok(Math.abs(y - position.y) < 0.1);
    assert.ok(y > SEA - 0.25);
    position.y = y;
    world.wade(position);
  }
  assert.ok(position.y < SEA);
  assert.ok(Math.abs(position.z - world.bounds) < 0.01);
  world.group.updateMatrixWorld(true);
  world.group.traverse(object => {
    assert.ok(object.matrixWorld.elements.every(Number.isFinite));
    if (!object.geometry) return;
    for (const [name, attribute] of Object.entries(object.geometry.attributes)) {
      assert.ok(attribute.array.every(Number.isFinite), name);
    }
  });
});
