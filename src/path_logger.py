import json
import os
import time

class PathLogger:
    def __init__(self):
        self.trajectory = []
        self.recording = False
        
    def start_recording(self):
        self.trajectory = []
        self.recording = True
        self.start_time = time.time()
        
    def log_step(self, x, y, speed, angle):
        if not self.recording:
            return
            
        t = time.time() - self.start_time
        self.trajectory.append({
            "t": round(t, 3),
            "x": round(x, 2),
            "y": round(y, 2),
            "speed": round(speed, 2),
            "angle": round(angle, 2)
        })
        
    def save_fastest(self, filename="fastest_lap.json", extra_metadata=None):
        if not self.trajectory:
            return
            
        data = {
            "trajectory": self.trajectory,
            "metadata": extra_metadata or {}
        }
        
        # Ensure directory exists if needed
        dirname = os.path.dirname(filename)
        if dirname:
            os.makedirs(dirname, exist_ok=True)
        
        with open(filename, 'w') as f:
            json.dump(data, f, indent=4)
        print(f"Saved fastest lap to {filename}")

    def reset(self):
        self.trajectory = []
