# 0008 — Room around the targets, fullscreen on the opening click and two keys per action

Date: 2026-11-24 · Status: accepted (fullscreen and Ctrl not yet tested by a human)

## Context

The user's requests:

- a box to show where the walls are;
- automatic fullscreen when the lesson opens;
- configurable keys, with **two per action**. Example: fire on click and on
  Ctrl to hold tracking.

The arena was a loose wall with a grid. When the camera turned, there was no
reference for the boundary.

## Decision

1. **The room** (`web/src/trainer/room.ts`) is a box with a front wall, floor,
   ceiling and side walls.
   - Its size comes from the scenario's `spec.box`, with 4 units of margin.
   - Polygons are clipped against the near plane, in camera space, before
     projecting (`projectPoly`/`projectSeg` in `world.ts`), because the floor
     and side walls pass behind the camera.
   - It can be turned off in Appearance.
2. **Fullscreen happens on the click that opens the scenario** (`App.fullscreenNow`),
   not on the arena click. `requestFullscreen` **consumes** the user
   activation, and a `requestPointerLock` right after it, on the same click,
   could fail.
3. **Controls** (`web/src/trainer/keys.ts`, Controls tab):
   - **Actions**: fire/hold and restart, each with a primary and a secondary key.
   - **What counts as a bind**: keyboard, right click and side buttons. The
     key uses `e.code` and, without it, `e.key`.
   - **Two keys on the same shot**: firing starts when the first one goes down
     and releases when the last one goes up. That way you can switch fingers
     without letting go of the tracking.
   - **Protections during the session**: no context menu and no Ctrl+wheel zoom.
   - **Esc still belongs to the browser**: it releases the mouse and stops the session.

## Rationale

- A room the size of the spawn area shows where targets **can** appear. It
  informs, rather than just decorating.
- Firing as a "set of pressed keys" is the simplest model that gives
  hold-with-two-binds behavior without inconsistent state.

## Consequences

- Browsers controlled by automation (the app's panel and Chrome via the
  extension) refuse fullscreen and pointer lock ("not granted"). These two
  flows need to be confirmed by a person.
- Ctrl+W and similar browser shortcuts can't be blocked.
