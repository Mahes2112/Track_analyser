import pygame
import os
import math
import sys
import random
import neat
from src.track_loader import load_track, get_start_position, get_start_position_and_angle, generate_checkpoints
from src.track_processor import process_track
from src.lap_timer import LapTimer
import numpy as np
import argparse
import json

# --- CONFIGURATION ---
WIDTH = 1500
HEIGHT = 800

SPEED_MULTIPLIER = 1.0  # Adjustable speed multiplier
TRACK_PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)), "uploads", "track_processed.png") # Default track
if not os.path.exists(TRACK_PATH):
     TRACK_PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)), "generate_track.py") # Fallback placeholder, logic handles retrieval later
GENERATION = 0
BEST_LAP_TIME = float('inf')
BEST_LAP_GEN = 0
FIRST_LAP_GEN = None # For dynamic speed scaling
TARGET_FPS = 60
CHECKPOINT_CURVATURES = []
BEST_SECTOR_TIMES = [] # Will be initialized based on num checkpoints


class Car:
    def __init__(self, start_pos, start_angle, max_respawns=0, grip=0.9, speed_mult=1.0):
        script_dir = os.path.dirname(os.path.abspath(__file__))
        self.original_image = pygame.image.load(os.path.join(script_dir, "Assets", "car.png"))
        self.original_image = pygame.transform.scale(self.original_image, (50, 50)) # Scale down a bit
        self.image = self.original_image
        self.rect = self.image.get_rect(center=start_pos)
        self.pos = pygame.math.Vector2(start_pos)
        self.angle = start_angle
        self.velocity = 0
        self.speed_mult = 1.0 # Unused in ancestor mode
        self.acceleration = 0.5
        self.braking = 0.8
        self.max_speed = 15 # Moderate fixed speed
        
        self.rotation_speed = 5.0 # Fixed aggressive steering
        
        # Scalar Physics (Ancestor Mode)
        # self.velocity is already defined above
        
        self.prev_steering = 0 # Steering smoothing (can be removed if strictly primitive)
        self.prev_throttle = 0 # Throttle smoothing
        self.total_dist_traveled = 0
        self.max_dist = 0 # Max potential distance (for progress calc)
        self.clearance = 0 # For fitness
        self.on_road = True
        
        self.dist_transform = None # Will be set later
        
        self.radars = []
        self.is_alive = True
        self.distance = 0
        self.time_spent = 0
        self.lap_path = [] # Store coordinates for best lap replay
        self.idle_counter = 0 # Anti-idle mechanism
        
        # Checkpoints
        self.checkpoints = [] # List of (x, y)
        self.next_checkpoint_id = 0
        self.total_checkpoints_passed = 0
        self.time_since_checkpoint = 0
        self.checkpoint_max_time = 250 # Increased from 150 to allow exploration
        
        # Respawn System
        self.respawn_count = 0
        self.max_respawns = max_respawns
        self.grip = grip
        self.off_road_timer = 0
        self.last_valid_checkpoint_idx = 0
        self.distance = 0
        self.time_spent = 0
        self.idle_counter = 0 # Anti-idle mechanism
        
        # Stagnation Logic
        self.max_progress = 0 # Track best progress for timeout
        self.stagnation_timer = 0
        
        # Physics
        self.drag = 0.02
        self.friction = 0.99 # Reduced friction (was 0.98) to allow coasting

        # Sector Timing
        self.current_sector_time = 0
        self.last_sector_time = 0
        
        # Path Recording (New)
        self.lap_path = [] # List of (x, y) tuples
        
    def update(self, action_steer, action_throttle, track_mask, track_surface, curvatures=None):
        if not self.is_alive:
            return

        # Action 0: Steer (-1 to 1)
        # Action 1: Throttle/Brake (-1 to 1)
        
        # --- SCALAR PHYSICS (True Ancestor Baseline) ---
        
        # 1. Apply Steering
        # Simple direct steering
        if abs(action_steer) > 0.1:
             self.angle += action_steer * self.rotation_speed
        
        # 2. Apply Acceleration/Braking
        if action_throttle > 0:
            self.velocity += action_throttle * self.acceleration
        else:
            # Braking / Reverse
            self.velocity += action_throttle * self.braking 
            
        # 3. Apply Drag/Friction
        # Simple scalar friction
        if self.velocity > 0:
             self.velocity -= 0.05 # Rolling resistance
             if self.velocity < 0: self.velocity = 0
        elif self.velocity < 0:
             self.velocity += 0.05
             if self.velocity > 0: self.velocity = 0
             
        # 4. Max Speed Clamp
        self.velocity = max(-5, min(self.velocity, self.max_speed))
        
        # 5. Move Logic (Scalar -> Vector for Position)
        # Based ONLY on heading (No Drift)
        rad = math.radians(360 - self.angle)
        dx = math.cos(rad) * self.velocity
        dy = math.sin(rad) * self.velocity
        
        self.pos.x += dx
        self.pos.y += dy
        
        # Update Clearance / On-Road Status
        if self.dist_transform is not None:
             x, y = int(self.pos.x), int(self.pos.y)
             if 0 <= x < WIDTH and 0 <= y < HEIGHT:
                 self.clearance = self.dist_transform[y, x]
                 self.on_road = self.clearance > 0
             else:
                 self.clearance = 0
                 self.on_road = False
        
        # Off-Road Timer (Instant Death in Ancestor Mode usually, but keeping timer for now)
        if not self.on_road:
            self.is_alive = False # Instant death
        
        self.rect.center = self.pos
        self.distance += self.velocity 
        self.time_spent += 1
        
        # Record Path (Every frame)
        self.lap_path.append((int(self.pos.x), int(self.pos.y)))
        
        # Update checkpoints progress
        self.checkpoints_progress()
        
        # Stagnation / Idle Check
        self.check_stagnation()
        
        # Rotate Image
        self.image = pygame.transform.rotate(self.original_image, self.angle)
        self.rect = self.image.get_rect(center=self.rect.center)

        # Check Collision (Walls)
        self.check_collision(track_mask)

        # Update Radars
        self.check_radar(track_mask)

        # Update Sector Timer
        self.current_sector_time += 1
        
    def checkpoints_progress(self):
        if not self.checkpoints:
            return
            
        target = self.checkpoints[self.next_checkpoint_id]
        dist = math.hypot(self.pos.x - target[0], self.pos.y - target[1])
        
        if dist < 100:
            self.next_checkpoint_id = (self.next_checkpoint_id + 1) % len(self.checkpoints)
            self.total_checkpoints_passed += 1
            self.time_since_checkpoint = 0
            
    def get_reward(self):
        # --- ANCESTOR FITNESS FUNCTION ---
        # Pure Checkpoint Progress
        
        if not self.checkpoints:
             return self.distance / 10.0
             
        # Main Reward: Checkpoints Passed
        reward = self.total_checkpoints_passed * 10.0
        
        # Distance to next checkpoint (0-10 bonus) for smooth gradient
        target = self.checkpoints[self.next_checkpoint_id % len(self.checkpoints)]
        dist = math.hypot(self.pos.x - target[0], self.pos.y - target[1])
        reward += (1000.0 - min(dist, 1000.0)) / 100.0
        
        return max(0.0, reward)
            
    def attempt_respawn(self):
        # Triggered by wall hit or continuous off-road
        
        # Criteria: Proven skill (passed 5 checkpoints) and has respawns left
        if self.total_checkpoints_passed >= 5 and self.respawn_count < self.max_respawns:
             # Respawn Logic
             self.respawn_count += 1
             
             # Calculate buffer checkpoint (Go back 4)
             # current next is `next_checkpoint_id`.
             # The one we just passed was `next - 1`.
             # So we want `(next - 4)`?
             # Let's say next is 10. We passed 9. 
             # We want to go back to say 6.
             # So 10 - 4 = 6. Correct.
             
             respawn_idx = (self.next_checkpoint_id - 4) % len(self.checkpoints)
             respawn_pos = self.checkpoints[respawn_idx]
             
             # Teleport
             self.pos = pygame.math.Vector2(respawn_pos)
             self.rect.center = self.pos
             
             # Reset Physics
             self.velocity = 0
             self.vel_x = 0
             self.vel_y = 0
             self.prev_steering = 0
             self.prev_throttle = 0
             self.off_road_timer = 0
             self.slip_angle = 0
             
             # Reset Target
             # If we are at 6, next target is 7.
             self.next_checkpoint_id = (respawn_idx + 1) % len(self.checkpoints)
             
             # Orient towards next checkpoint
             target = self.checkpoints[self.next_checkpoint_id]
             dx = target[0] - self.pos.x
             dy = target[1] - self.pos.y
             angle_rad = math.atan2(dy, dx)
             self.angle = (360 - math.degrees(angle_rad)) % 360
             
             # Penalty
             self.fitness_penalties += 200.0
             print(f"Car Respawned! (Count: {self.respawn_count}/{self.max_respawns})")
             
        else:
             self.is_alive = False

    def check_stagnation(self):
        # 1. Low Velocity (Idle) Check
        if self.velocity < 1.0:
            self.idle_counter += 1
            if self.idle_counter > 150: # ~2.5 seconds
                self.is_alive = False
                return
        else:
            self.idle_counter = 0

        # 2. Checkpoint Progress Check (Continuous)
        if not self.checkpoints:
             return
             
        target = self.checkpoints[self.next_checkpoint_id]
        dist = math.hypot(self.pos.x - target[0], self.pos.y - target[1])
        
        # Current Progress Score:
        # Checkpoints * 1000 + (1000 - dist_to_next)
        # This increases as we get closer to the next checkpoint.
        current_progress = (self.total_checkpoints_passed * 1000.0) + (1000.0 - min(dist, 1000.0))
        
        # If progress improved significantly, reset timer
        if current_progress > self.max_progress + 20: # Must improve by 20 units (~20 pixels) to reset
             self.max_progress = current_progress
             self.stagnation_timer = 0
        else:
             self.stagnation_timer += 1
             
        # Kill if stagnation exceeds limit
        if self.stagnation_timer > 250: # ~4 seconds without significant progress
             self.is_alive = False
        
    def check_collision(self, track_mask):
        # track_mask: 1 = Wall, 0 = Safe
        # Simple point check or mask overlap
        # Using mask overlap is better but computationally expensive if we do full mask each frame.
        # Let's check the 4 corners or just center for now, or use mask.get_at
        
        # Check center first
        offset_x = int(self.pos.x)
        offset_y = int(self.pos.y)
        
        if 0 <= offset_x < WIDTH and 0 <= offset_y < HEIGHT:
            if track_mask.get_at((offset_x, offset_y)) == 1:
                self.attempt_respawn()
                return
        else:
            self.attempt_respawn() # Out of bounds
            return

        # Check corners to be safe (Collision with wall)
        # For performance, maybe just center and front point?
        # Let's stick to center for now to avoid complexity, or lightweight radar check 0 distance.
        pass

    def check_radar(self, track_mask):
        self.radars.clear()
        radar_angles = [-90, -45, 0, 45, 90]
        
        for d in radar_angles:
            angle = 360 - (self.angle + d)
            length = 0
            max_len = 200
            
            x, y = int(self.pos.x), int(self.pos.y)
            
            while length < max_len:
                x = int(self.pos.x + math.cos(math.radians(angle)) * length)
                y = int(self.pos.y + math.sin(math.radians(angle)) * length)
                
                if 0 <= x < WIDTH and 0 <= y < HEIGHT:
                     if track_mask.get_at((x, y)) == 1:
                         break # Hit wall
                else:
                    break # Hit world bound
                    
                length += 5 # Step size
            
            self.radars.append([(x, y), length])

    def set_checkpoints(self, checkpoints):
        self.checkpoints = checkpoints
        if not checkpoints:
            return
            
        # Find closest checkpoint as starting point (index)
        # Calculate distances to all checkpoints
        min_dist = float('inf')
        closest_idx = 0
        
        for i, pt in enumerate(checkpoints):
            dist = self.pos.distance_to(pygame.math.Vector2(pt))
            if dist < min_dist:
                min_dist = dist
                closest_idx = i
        
        # Set next checkpoint to be the one AFTER the closest one
        # This assumes we are spawning ON or NEAR a checkpoint
        self.next_checkpoint_id = (closest_idx + 1) % len(checkpoints)
        print(f"Car initialized. Closest Checkpoint: {closest_idx}. Next Target: {self.next_checkpoint_id}")

    def check_checkpoint_progress(self):
        if not self.checkpoints:
            return
            
        # Check if we are close to next checkpoint
        # Checkpoint is (x, y)
        # Radius: 60px is quite generous. Let's make it 50px but debug draw will help.
        
        target = self.checkpoints[self.next_checkpoint_id % len(self.checkpoints)]
        dist = math.hypot(self.pos.x - target[0], self.pos.y - target[1])
        
        if dist < 50: # Reached
            self.next_checkpoint_id += 1
            self.total_checkpoints_passed += 1
            self.time_since_checkpoint = 0 # Reset Stagnation
            # print(f"Checkpoint {self.next_checkpoint_id-1} PASSED!")


    def draw(self, screen):
        screen.blit(self.image, self.rect.topleft)
        
        # Debug: Draw Checkpoints and Target
        if self.checkpoints:
             # Draw Target Line
             target_idx = self.next_checkpoint_id % len(self.checkpoints)
             target_pos = self.checkpoints[target_idx]
             pygame.draw.line(screen, (0, 255, 255), self.rect.center, target_pos, 2)
             
             # Draw Target Circle
             pygame.draw.circle(screen, (0, 255, 0), target_pos, 8) # Green target
             
             # Draw a few future checkpoints as small dots
             for i in range(1, 4):
                 idx = (self.next_checkpoint_id + i) % len(self.checkpoints)
                 pt = self.checkpoints[idx]
                 pygame.draw.circle(screen, (200, 200, 200), pt, 3)
             
             # Draw Last Passed (Red)
             prev_idx = (self.next_checkpoint_id - 1) % len(self.checkpoints)
             prev_pt = self.checkpoints[prev_idx]
             pygame.draw.circle(screen, (255, 0, 0), prev_pt, 5)

        # Draw Physics Debug
        # Removed Slip Angle Debug for Scalar Mode
            
        # Render basic stats above car
        # font is global in PyCar.py usually, but we need to pass it or accessible? 
        # Assuming font is available in main loop, we can't easily draw text here without font object.
        
        # Heading Vector (Yellow)
        rad = math.radians(360 - self.angle)
        end_pos = (self.pos.x + math.cos(rad) * 20, self.pos.y + math.sin(rad) * 20)
        pygame.draw.line(screen, (255, 255, 0), self.rect.center, end_pos, 2)

        # for r in self.radars:
        #     pygame.draw.line(screen, (0, 255, 0), self.rect.center, r[0], 1)
        #     pygame.draw.circle(screen, (0, 255, 0), r[0], 3)

    def get_data(self):
        # 5 Radars + 1 Speed = 6 Inputs
        inputs = [r[1] / 200.0 for r in self.radars]
        inputs.append(self.velocity / self.max_speed)
        return inputs


def calculate_curvature(checkpoints):
    """
    Calculates curvature for each checkpoint based on angle change.
    Returns list of values 0.0 (Straight) to 1.0 (Sharp Turn).
    """
    if len(checkpoints) < 3:
         return [0.0] * len(checkpoints)
         
    curvatures = []
    num = len(checkpoints)
    
    for i in range(num):
         # Points: Prev, Curr, Next
         p_prev = pygame.math.Vector2(checkpoints[(i - 1) % num])
         p_curr = pygame.math.Vector2(checkpoints[i])
         p_next = pygame.math.Vector2(checkpoints[(i + 1) % num])
         
         # Vectors
         v1 = p_curr - p_prev
         v2 = p_next - p_curr
         
         if v1.length() == 0 or v2.length() == 0:
              curvatures.append(0.0)
              continue
              
         # Angle
         try:
              angle = v1.angle_to(v2)
              # Angle is -180 to 180.
              # We care about magnitude of turn. 
              # 0 = Straight. 90 = Sharp. 180 = U-Turn.
              norm_curv = abs(angle) / 180.0
              
              # Boost low values to make shallow turns visible? 
              # Or valid metrics?
              # Let's stick to 0-1 linear.
              curvatures.append(norm_curv)
         except:
              curvatures.append(0.0)
              
    return curvatures


def run_simulation(genomes, config, stop_event=None, on_frame=None, on_status=None):
    global GENERATION, BEST_LAP_TIME, BEST_LAP_GEN, TARGET_FPS, TRACK_PATH, WIDTH, HEIGHT, FIRST_LAP_GEN
    
    # Initialize Pygame
    pygame.init()
    screen = pygame.display.set_mode((WIDTH, HEIGHT))
    clock = pygame.time.Clock()
    font = pygame.font.SysFont("Arial", 20)
    
    # Load Track
    # Load Track Logic
    if os.path.exists(TRACK_PATH):
        print(f"Loading track: {TRACK_PATH}")
    else:
        # Check for original
        original_path = os.path.join(os.path.dirname(os.path.abspath(__file__)), "uploads", "track_original.png")
        if os.path.exists(original_path):
             TRACK_PATH = original_path
             print(f"Processed track not found. Using original: {TRACK_PATH}")
        else:
             print(f"Track not found. Generating default track in uploads...")
             import generate_track
             default_track_path = os.path.join(os.path.dirname(os.path.abspath(__file__)), "uploads", "default_track.png")
             generate_track.create_test_track(default_track_path)
             TRACK_PATH = default_track_path
        
    track_surface, track_mask, dist_transform = load_track(TRACK_PATH)

    
    # Update dimensions based on track
    WIDTH, HEIGHT = track_surface.get_size()
    screen = pygame.display.set_mode((WIDTH, HEIGHT))
    
    start_pos = get_start_position(track_mask)
    
    # Generate Checkpoints
    checkpoints = generate_checkpoints(track_surface)
    
    # Calculate Curvatures
    # REMOVED for Simple Version
    # global CHECKPOINT_CURVATURES, BEST_SECTOR_TIMES
    # if checkpoints:
    #      CHECKPOINT_CURVATURES = calculate_curvature(checkpoints)
    #      BEST_SECTOR_TIMES = [float('inf')] * len(checkpoints)
    #      print(f"Generated {len(checkpoints)} checkpoints.")

    # Speed Scaling
    # FIXED SPEED for Simple Version
    global SPEED_MULTIPLIER
    SPEED_MULTIPLIER = 0.8 # Constant moderately fast speed
    print(f"Generation {GENERATION}: Fixed Speed Multiplier {SPEED_MULTIPLIER}")

    # Define Finish Line (Simple: Vertical line at start pos)

    
    # Define Finish Line (Simple: Vertical line at start pos)
    # We'll make a rect 10px wide, spanning some height at start_pos
    # This is a simplification. Ideally user clicks.
    # We'll try to find the "Road Width" at start pos to make a good finish line, 
    # or just make it big enough.
    finish_line_rect = pygame.Rect(start_pos[0] - 50, start_pos[1] - 50, 100, 100) # Generous box
    
    # Init Nets and Cars
    nets = []
    cars = []
    ge = []
    
    for _, g in genomes:
        net = neat.nn.FeedForwardNetwork.create(g, config)
        nets.append(net)
        c = Car(start_pos, 0, max_respawns=0, grip=0.9, speed_mult=SPEED_MULTIPLIER)
        cars.append(c)
        c.set_checkpoints(checkpoints) # Assign checkpoints
        c.dist_transform = dist_transform # Assign clearance map
        g.fitness = 0
        ge.append(g)
        # Initial radar check
        c.check_radar(track_mask)
        
    # Lap Timers
    lap_timers = [LapTimer(finish_line_rect) for _ in cars]
        
    GENERATION += 1
    
    # Simulation Loop
    run = True
    start_time = pygame.time.get_ticks()
    
    # UI Elements (Optimized: Render once, update on change)
    if BEST_LAP_TIME == float('inf'):
         best_str = "00.000"
    else:
         best_str = f"{BEST_LAP_TIME:06.3f}"
    text_best_surface = font.render(f"Best Lap: {best_str}", True, (255, 0, 0))
    
    # Limit max time per generation to avoid infinite circles
    MAX_TIME = 60000 # 60 seconds
    last_debug_time = 0
    
    while run:
        # Web Mode: Check Stop
        if stop_event and stop_event.is_set():
            run = False
            
        # Event Handling
        for event in pygame.event.get():
            if event.type == pygame.QUIT:
                sys.exit(0)
            elif event.type == pygame.KEYDOWN:
                if event.key == pygame.K_PLUS or event.key == pygame.K_KP_PLUS or event.key == pygame.K_EQUALS:
                    TARGET_FPS += 10
                elif event.key == pygame.K_MINUS or event.key == pygame.K_KP_MINUS:
                    TARGET_FPS = max(10, TARGET_FPS - 10)
                elif event.key == pygame.K_0 or event.key == pygame.K_KP0:
                    TARGET_FPS = 60
                
        # Update Cars
        alive_count = 0
        
        for i, car in enumerate(cars):
            if car.is_alive:
                alive_count += 1
                
                # Get Action from Net
                output = nets[i].activate(car.get_data())
                # NN outputs are typically clamped/activated.
                # Assuming Tanh (-1 to 1) or Clamp needed.
                steer = output[0] # -1 to 1
                throttle = output[1] # -1 to 1
                
                # Update Car Physics
                car.update(steer, throttle, track_mask, track_surface, curvatures=CHECKPOINT_CURVATURES)
                
                # Record Path (Every frame)
                # Ensure we don't record too many points (maybe every 5th frame?)
                # For now every frame for smoothness
                car.lap_path.append([int(car.pos.x), int(car.pos.y)])
                
                # Fitness Logic
                # Reward for distance, punish for time?
                # Actually standard NEAT approach: fitness = distance.
                # But we want to optimize Lap Time. 
                # If they crash, low fitness.
                # If they complete lap, HIGH fitness.
                # If they complete lap, HIGH fitness.
                ge[i].fitness = car.get_reward()
                
                # Lap Checking
                
                # Lap Checking
                if lap_timers[i].check_finish_line(car.rect, car.distance):
                    lap_time = lap_timers[i].last_lap_time
                    
                    # LAP COMPLETION BONUS based on TIME
                    # Faster lap = Higher reward
                    # Old: 10000 / time. 
                    # New: 50000 / time (Much stronger pressure)
                    safe_lap_time = max(lap_time, 1.0)
                    bonus = 50000.0 / safe_lap_time
                    
                    # Bonus for beating best lap
                    if lap_time < BEST_LAP_TIME and BEST_LAP_TIME != float('inf'):
                        # Reward relative improvement
                        improvement = BEST_LAP_TIME - lap_time
                        bonus += improvement * 1000.0
                        print(f"!!! NEW RECORD !!! Improvement: -{improvement:.2f}s")
                        
                    ge[i].fitness += bonus 
                    print(f"Lap Finished! Time: {lap_time:.2f}s. Bonus: {bonus:.0f}")
                    
                    
                    # DYNAMIC SPEED SCALING REMOVED
                    # SPEED_MULTIPLIER stays constant
                    
                    
                    
                    # Logic: If it's the first ever lap, it IS the best lap.
                    # Or if it's faster than best.
                    is_new_record = False
                    if BEST_LAP_TIME == float('inf') or lap_time < BEST_LAP_TIME:
                         is_new_record = True
                         
                    if is_new_record:
                        print(f"[DEBUG] NEW RECORD DETECTED! Lap: {lap_time}")
                        
                        # New Best Lap Logic
                        BEST_LAP_TIME = float(lap_time)
                        BEST_LAP_GEN = GENERATION
                        
                        if FIRST_LAP_GEN is None:
                            FIRST_LAP_GEN = GENERATION
                        
                        print(f"New Best Lap: {lap_time:06.3f}s (Gen {GENERATION})")
                        print(f"[DEBUG] Path Length for this lap: {len(cars[i].lap_path)}")
                        
                        # Update Best Lap UI Surface
                        text_best_surface = font.render(f"Best Lap: {lap_time:06.3f}", True, (255, 0, 0))
                        

                        # Signal new record for web (frame capture)

                        # Signal new record for web (frame capture)
                        if on_status:
                             on_status({"new_record_flag": True})
                        
                        # SAVE BEST DATA
                        try:
                            # Use the car's recorded path, not path_logger
                            best_path = cars[i].lap_path
                            print(f"[DEBUG] Saving best lap path with {len(best_path)} points to uploads/best_lap_path.json")
                            
                            # Ensure uploads dir exists (should be handled earlier, but safe measure)
                            if not os.path.exists("uploads"):
                                os.makedirs("uploads")
                                
                            path_file = os.path.join("uploads", "best_lap_path.json")
                            with open(path_file, "w") as f:
                                json.dump(best_path, f)
                                f.flush()
                                os.fsync(f.fileno())
                                
                            # 2. Time TXT
                            time_file = os.path.join("uploads", "best_lap_time.txt")
                            with open(time_file, "w") as f:
                                f.write(f"{lap_time:.3f}")
                        except Exception as e:
                            print(f"Error saving best lap data: {e}")
                            
                    # Reset path for next lap
                    car.lap_path = []
                
        # Debug Print Slip Angle
        # Check if all dead or timeout
        if alive_count == 0 or (pygame.time.get_ticks() - start_time > MAX_TIME):
            break
            
        # Draw
        screen.blit(track_surface, (0, 0))
        
        # Draw Finish Line Debug
        # pygame.draw.rect(screen, (255, 0, 0), finish_line_rect, 1)
        
        for car in cars:
            if car.is_alive:
                car.draw(screen)
                
        # UI
        text_gen = font.render(f"Gen: {GENERATION}", True, (255, 0, 0))
        text_alive = font.render(f"Alive: {alive_count}", True, (255, 0, 0))
        text_fps = font.render(f"Speed: {TARGET_FPS} FPS", True, (0, 255, 0))
        
        screen.blit(text_gen, (10, 10))
        screen.blit(text_alive, (10, 40))
        screen.blit(text_best_surface, (10, 70))
        screen.blit(text_fps, (10, 100))
        
        # HUD Debug (Simplified)
        if alive_count > 0:
             leader = next((c for c in cars if c.is_alive), None)
             if leader:
                  pass # Keep it clean

        if on_status:
            status = {
                "generation": GENERATION,
                "alive": alive_count,
                "best_lap_time": BEST_LAP_TIME if BEST_LAP_TIME != float('inf') else 0,
                "fps": int(clock.get_fps())
            }
            on_status(status)
            
        if on_frame:
            # Capture as RGB string
            try:
                data = pygame.image.tostring(screen, 'RGB')
                on_frame(data, WIDTH, HEIGHT)
            except Exception as e:
                print(f"Error capturing frame: {e}")
        
        pygame.display.flip()
        clock.tick(TARGET_FPS)

if __name__ == "__main__":
    # Parse arguments
    parser = argparse.ArgumentParser(description="Run AI Car Simulation")
    parser.add_argument("--track", type=str, help="Path to the track image")
    parser.add_argument("--process", action="store_true", help="Process the track image (convert to mask)")
    parser.add_argument("--force-firstlap", action="store_true", help="Debug: Force curriculum phase 2 immediately")
    args = parser.parse_args()

    if args.track:
        TRACK_PATH = args.track
        if args.process:
            print(f"Processing track: {TRACK_PATH}")
            try:
                TRACK_PATH = process_track(TRACK_PATH)
                print(f"Using processed track: {TRACK_PATH}")
            except Exception as e:
                print(f"Error processing track: {e}")
                sys.exit(1)
        
    local_dir = os.path.dirname(__file__)
    config_path = os.path.join(local_dir, "config-feedforward.txt")
    
    config = neat.config.Config(neat.DefaultGenome, neat.DefaultReproduction,
                                neat.DefaultSpeciesSet, neat.DefaultStagnation,
                                config_path)
                                
    # Load checkpoint if exists?
    # For now fresh start.
    
    # Update config to match observation space?
    # We have 5 radars + 1 speed = 6 inputs.
    # Config file should be checked.
                                
    p = neat.Population(config)
    p.add_reporter(neat.StdOutReporter(True))
    stats = neat.StatisticsReporter()
    p.add_reporter(stats)
    
    # Run for 50 generations
    # Run for 200 generations
    winner = p.run(run_simulation, 200)
    print("Training Finished.")
