import time

class LapTimer:
    def __init__(self, finish_line_rect):
        """
        finish_line_rect: pygame.Rect defining the finish line.
        """
        self.finish_line = finish_line_rect
        self.start_time = 0
        self.last_lap_time = 0
        self.best_lap_time = float('inf')
        self.on_track = False # True if car has started moving/crossed start
        self.laps_completed = 0
        
        self.lap_start_distance = 0
        self.MIN_LAP_DISTANCE = 1500 # Minimum pixels to travel for a valid lap
        
        # Anti-cheat / Debounce: don't count lap if crossed twice in 1 second

        self.last_cross_time = 0
        self.has_left_finish_line = False

        
    def reset(self):
        self.start_time = time.time()
        self.laps_completed = 0
        self.on_track = True
        self.has_left_finish_line = False


    def check_finish_line(self, car_rect, car_distance):
        """
        Checks if car rect collides with finish line.
        Returns True if a NEW lap is completed.
        """
        if self.finish_line.colliderect(car_rect):
            current_time = time.time()
            if current_time - self.last_cross_time > 1.0: # 1 second debounce
                self.last_cross_time = current_time
                
                if self.laps_completed == 0:
                     # First crossing starts the timer (rolling start)
                     self.start_time = current_time
                     self.lap_start_distance = car_distance
                     self.laps_completed = 1
                     self.has_left_finish_line = False
                     return False
                else:
                    if not self.has_left_finish_line:
                        return False # Driven backwards or stayed on line
                    
                    # Check Minimum Distance to prevent short laps
                    dist_traveled = car_distance - self.lap_start_distance
                    if dist_traveled < self.MIN_LAP_DISTANCE:
                        return False 
                        
                    # Subsequent crossings are laps
                    lap_time = current_time - self.start_time
                    self.last_lap_time = lap_time
                    if lap_time < self.best_lap_time:
                        self.best_lap_time = lap_time
                    
                    self.start_time = current_time # Reset for next lap
                    self.lap_start_distance = car_distance
                    self.laps_completed += 1
                    self.has_left_finish_line = False
                    return True
        else:
            self.has_left_finish_line = True
            
        return False

    def get_current_lap_time(self):
        if self.laps_completed > 0:
            return time.time() - self.start_time
        return 0.0
