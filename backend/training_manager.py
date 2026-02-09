import threading
import sys
import os
import cv2
import numpy as np
import neat
import time
from io import BytesIO

# Import PyCar
# Assumes sys.path is set in main.py
import PyCar

class TrainingManager:
    _instance = None

    def __new__(cls):
        if cls._instance is None:
            cls._instance = super(TrainingManager, cls).__new__(cls)
            cls._instance.initialized = False
        return cls._instance

    def __init__(self):
        if self.initialized:
            return
        self.initialized = True
        
        self.thread = None
        self.stop_event = threading.Event()
        self.is_running = False
        
        self.latest_frame = None
        self.latest_status = {
            "generation": 0,
            "alive": 0,
            "best_lap_time": 0,
            "fps": 0,
            "running": False
        }
        
        # Configuration
        self.config_path = os.path.join(os.path.dirname(PyCar.__file__), "config-feedforward.txt")

    def start_training(self, track_path=None):
        if self.is_running:
            return
        
        self.is_running = True
        self.stop_event.clear()
        
        def run_neat():
            try:
                # Load Config
                config = neat.config.Config(neat.DefaultGenome, neat.DefaultReproduction,
                                            neat.DefaultSpeciesSet, neat.DefaultStagnation,
                                            self.config_path)
                
                # Check for existing population?
                # For now always new
                p = neat.Population(config)
                p.add_reporter(neat.StdOutReporter(True))
                stats = neat.StatisticsReporter()
                p.add_reporter(stats)
                
                # Run
                # We wrap run_simulation to handle StopEvent propagation
                def eval_genomes(genomes, config):
                    if self.stop_event.is_set():
                        raise InterruptedError("Stopped by user")
                        
                    # Inject track path if provided
                    if track_path:
                        import PyCar
                        PyCar.TRACK_PATH = track_path
                        
                    PyCar.run_simulation(genomes, config, 
                                         stop_event=self.stop_event, 
                                         on_frame=self._on_frame, 
                                         on_status=self._on_status)
                                         
                    if self.stop_event.is_set():
                        raise InterruptedError("Stopped by user")

                p.run(eval_genomes, 1000) # Run for 1000 generations
                
            except InterruptedError:
                print("Training stopped.")
            except Exception as e:
                print(f"Training error: {e}")
            finally:
                self.is_running = False
                self.latest_status["running"] = False

        self.thread = threading.Thread(target=run_neat, daemon=True)
        self.thread.start()

    def stop_training(self):
        if self.is_running:
            self.stop_event.set()
    
    def get_status(self):
        self.latest_status["running"] = self.is_running
        return self.latest_status

    def get_frame(self):
        return self.latest_frame

    def _on_status(self, status):
        self.latest_status.update(status)
        
        # Check if new best lap, if so save frame?
        # status has "best_lap_time"
        # Logic: If best lap time changed significantly (or just rely on PyCar to signal?)
        # Better: PyCar signals "new_record" in status?
        pass

    def _on_frame(self, data_rgb, width, height):
        # Data is a bytes object of RGB pixels
        # Convert to numpy array
        
        try:
            # Create numpy array from buffer
            # Pygame data is width * height * 3
            img = np.frombuffer(data_rgb, dtype=np.uint8).reshape((height, width, 3))
            
            # Swap RB (Pygame RGB -> OpenCV BGR)
            img = cv2.cvtColor(img, cv2.COLOR_RGB2BGR)
            
            # Encode
            ret, jpeg = cv2.imencode('.jpg', img)
            if ret:
                self.latest_frame = jpeg.tobytes()
                
                # Check if we need to save best lap frame
                # This requires sync with status update. 
                # Simplest way: Check a flag in TrainingManager set by _on_status
                if self.latest_status.get("new_record_flag"):
                    with open("uploads/best_lap_frame.jpg", "wb") as f:
                        f.write(self.latest_frame)
                    self.latest_status["new_record_flag"] = False # Reset
                
        except Exception as e:
            print(f"Frame encoding error: {e}")
