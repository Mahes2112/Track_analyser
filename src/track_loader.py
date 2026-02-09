import pygame
import cv2
import numpy as np

def load_track(image_path):
    """
    Loads the track image and creates a collision mask.
    Assumes:
    - White (or near white) is Drivable Road.
    - Black (or non-white) is Wall/Off-track.
    
    Returns:
    - track_surface: Pygame surface of the track.
    - track_mask: Pygame mask where 1 = Wall/Crash (Non-White), 0 = Safe (White).
    """
    try:
        track_surface = pygame.image.load(image_path).convert()
    except pygame.error as e:
        print(f"Unable to load track image: {image_path}")
        raise e

    # Create a mask for collision.
    # In Pygame masks, 1 usually means "solid".
    # We want the car to collide with "Not Road".
    # So we threshold: if color is NOT white-ish, it is a wall (1).
    
    # Create mask directly from threshold
    road_mask = pygame.mask.from_threshold(track_surface, (255, 255, 255), (30, 30, 30))
    
    # Invert the mask to get walls
    # pygame.mask.Mask.invert() modifies in-place in some versions
    road_mask.invert()
    track_mask = road_mask
    
    # Calculate Distance Transform (Clearance Map)
    width, height = track_mask.get_size()
    mask_array = np.zeros((height, width), dtype=np.uint8)
    
    # We need a mask where Road = 1 and Wall = 0 for distanceTransform
    # track_mask: 1 = Wall, 0 = Road
    # So we inverse the logic for the numpy array
    for y in range(height):
        for x in range(width):
            if track_mask.get_at((x, y)) == 0:
                mask_array[y, x] = 1
                
    dist_transform = cv2.distanceTransform(mask_array, cv2.DIST_L2, 5)
    
    return track_surface, track_mask, dist_transform

def get_start_position(track_mask):
    """
    Finds a valid starting position on the road.
    Uses Distance Transform to find the point furthest from any wall.
    """
    width, height = track_mask.get_size()
    
    # Convert mask to numpy array
    # 0 = Safe (Road), 1 = Wall
    # Pygame mask to numpy: 1 is set bit, 0 is unset
    # We want Road=1, Wall=0 for distance transform
    
    mask_array = np.zeros((height, width), dtype=np.uint8)
    for y in range(height):
        for x in range(width):
            if track_mask.get_at((x, y)) == 0:
                mask_array[y, x] = 1
                
    # Distance Transform
    # Finds distance to nearest 0 pixel (Wall)
    dist_transform = cv2.distanceTransform(mask_array, cv2.DIST_L2, 5)
    
    # Find max distance location (safest point)
    _, max_val, _, max_loc = cv2.minMaxLoc(dist_transform)
    
    if max_val > 0:
        return max_loc # (x, y)
    
    return (100, 100) # Fallback

def get_start_position_and_angle(track_mask):
    """
    Tries to find a good start pos and orientation.
    """
    start_pos = get_start_position(track_mask)
    # Default angle 0
    return start_pos, 0

def generate_checkpoints(track_surface):
    """
    Generates checkpoints along the track using skeletonization.
    Returns: list of (x, y) tuples.
    """
    try:
        # Convert surface to array
        # This is a bit complex directly from Surface, so we might need to rely on the image path or process the surface.
        # But commonly we load the image again or we access the pixel array.
        # For simplicity and robustness, let's assume we pass the image path or we rely on the surface being white/black.
        
        # Actually, let's look at how we call it. We can pass the mask or surface.
        # OpenCV needs an image (numpy array).
        
        # Pygame Surface -> Numpy Array (H, W, 3)
        view = pygame.surfarray.array3d(track_surface)
        # Transpose/Rotate because Pygame is (W, H) and OpenCV is (H, W) usually expectation
        # pygame.surfarray.array3d returns (W, H, 3).
        # We need (H, W, 3).
        img_array = np.transpose(view, (1, 0, 2))
        
        # BRG to Grayscale
        # img_array is RGB (if loaded that way).
        # OpenCV uses BGR usually, but for grayscale conversion from RGB: 
        gray = cv2.cvtColor(img_array, cv2.COLOR_RGB2GRAY)
        
        # Threshold
        _, binary = cv2.threshold(gray, 127, 255, cv2.THRESH_BINARY)
        
        # Dilate/Close aggressively to bridge gaps in the road
        # The track might have gaps or be thin.
        kernel = np.ones((15,15), np.uint8)
        binary = cv2.morphologyEx(binary, cv2.MORPH_CLOSE, kernel)
        
        # DEBUG: Check contours of the closed binary
        debug_contours, _ = cv2.findContours(binary, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_NONE)
        if len(debug_contours) > 0:
             max_c = max(debug_contours, key=cv2.contourArea)
             print(f"Binary Road Contour Area: {cv2.contourArea(max_c)} Length: {len(max_c)}")
        else:
             print("Binary Road has NO contours!")

        # Skeletonize
        skeleton = np.zeros(binary.shape, np.uint8)
        element = cv2.getStructuringElement(cv2.MORPH_CROSS, (3, 3))
        temp_img = binary.copy()
        
        done = False
        while not done:
            eroded = cv2.erode(temp_img, element)
            temp = cv2.dilate(eroded, element)
            temp = cv2.subtract(temp_img, temp)
            skeleton = cv2.bitwise_or(skeleton, temp)
            temp_img = eroded.copy()
            if cv2.countNonZero(temp_img) == 0:
                done = True
                
        # Find all skeleton pixels
        # numpy returns (row, col) -> (y, x)
        ys, xs = np.where(skeleton > 0)
        points = np.column_stack((xs, ys))
        
        if len(points) == 0:
            return []
            
        print(f"Total Skeleton Pixels: {len(points)}")
        
        # Order points using Nearest Neighbor (TSP-ish greedy)
        # 1. Start at an arbitrary point (e.g. 0)
        ordered_points = []
        current_idx = 0
        current_point = points[0]
        
        # Use a boolean mask for visited
        visited = np.zeros(len(points), dtype=bool)
        visited[0] = True
        ordered_points.append(tuple(current_point))
        
        # Naive greedy: O(N^2)
        # For N=3000, 9M ops ~ 1-2 seconds. Acceptable for startup.
        # Speed up: Only look at unvisited.
        
        remaining_count = len(points) - 1
        
        while remaining_count > 0:
            # Get unvisited points
            unvisited_indices = np.where(~visited)[0]
            unvisited_points = points[unvisited_indices]
            
            # Find nearest to current_point
            dists = np.sum((unvisited_points - current_point)**2, axis=1)
            min_idx = np.argmin(dists)
            
            # Update
            actual_idx = unvisited_indices[min_idx]
            visited[actual_idx] = True
            current_point = points[actual_idx]
            ordered_points.append(tuple(current_point))
            remaining_count -= 1
            
        # Downsample
        step = 40 # Checks every 40th pixel in the ordered path
        checkpoints = ordered_points[::step]
        
        # print(f"Generated {len(checkpoints)} checkpoints from {len(points)} skeleton points.")
        return checkpoints
        
    except Exception as e:
        print(f"Error generating checkpoints: {e}")
        return []

