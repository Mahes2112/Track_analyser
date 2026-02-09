# Physics Parameters - Current Implementation

This document details the exact physics constants and formulas used in `PyCar.py`.

## Core Variables
- **`self.angle`**: Heading angle in **degrees**.
    - 0 degrees = Right (East).
    - Increases Counter-Clockwise (standard math), BUT Pygame Y is down, so the rendering/movement logic uses `360 - angle` to map it correctly.
- **`self.velocity`**: Scalar speed (pixels/frame).
    - Positive = Forward.
    - Negative = Reverse.
- **`self.pos`**: Position vector `(x, y)` in pixels.
- **`SPEED_MULTIPLIER`**: Global scaling factor (starts at 1.0, increases by 0.2 every 5 generations, max 2.0).

## Constants & Coefficients
| Parameter | Base Value | Scaled Value (with Multiplier) | Description |
| :--- | :--- | :--- | :--- |
| **Acceleration** | 0.5 | `0.5 * SPEED_MULTIPLIER` | Added to velocity when throttle > 0. |
| **Braking** | 0.8 | `0.8 * SPEED_MULTIPLIER` | Added to velocity when throttle < 0 (braking/reverse). |
| **Max Speed** | 20.0 | `20.0 * SPEED_MULTIPLIER` | Hard clamp on maximum velocity. |
| **Friction** | 0.99 | *Constant* | Multiplicative drag per frame (`vel *= 0.99`). |
| **Drag** | 0.02 | *Constant* | Linear subtractive drag per frame (`vel -= 0.02`). |
| **Base Rotation** | 5.0 | `5.0 * SPEED_MULTIPLIER` | Degrees turned per frame at low speed. |

## Steering Logic
- **Input (`action_steer`)**: Neural Net output, range `[-1.0, 1.0]`.
- **Logic Step 1 - Deadzone**:
```python
if abs(action_steer) < 0.1:
    action_steer = 0
```
- **Logic Step 2 - Smoothing (Low-Pass Filter)**:
```python
action_steer = self.prev_steering * 0.7 + action_steer * 0.3
```
- **Logic Step 3 - Speed Dependent Sensitivity**:
```python
speed_factor = max(1.0, abs(self.velocity) * 0.4) 
rotation_speed = self.base_rotation_speed / speed_factor
```
- **Logic Step 4 - Straight Line Stability**:
If radar sensors 1 & 3 (45 deg) and 0 & 4 (90 deg) are symmetrical and "open":
```python
rotation_speed *= 0.5
```

## Update Loop (Integration)
The simulation runs at **60 FPS** (`clock.tick(60)`).
Integration step per frame:

1.  **Steering Update**:
    `self.angle += action_steer * rotation_speed`
2.  **Throttle Update**:
    `self.velocity += action_throttle * self.acceleration` (if > 0)
3.  **Friction/Drag**:
    `self.velocity *= self.friction`
    `self.velocity -= self.drag` (if > 0)
4.  **Clamping**:
    `self.velocity` clamped between `[-5, self.max_speed]`
5.  **Position Update**:
```python
rad = math.radians(360 - self.angle)
self.pos.x += math.cos(rad) * self.velocity
self.pos.y += math.sin(rad) * self.velocity
```

## Coordinate System Note
- **X**: Increases Right.
- **Y**: Increases Down.
- **0 Degrees**: Right (1, 0).
- **Rotation**: `math.cos(360 - angle)` implies `angle` effectively rotates Counter-Clockwise visually, but correct trig is applied for Downward-Y.
