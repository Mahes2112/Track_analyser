
import cv2
import numpy as np
import os

def process_track(image_path, output_path=None):
    """
    Process a track image to create a binary mask where the road is white and background is black.
    
    Args:
        image_path (str): Path to the input image.
        output_path (str, optional): Path to save the processed mask. 
                                     If None, saves as 'processed_<filename>.png'.
    
    Returns:
        str: Path to the processed image.
    """
    if not os.path.exists(image_path):
        raise FileNotFoundError(f"Image not found: {image_path}")
        
    # Load image
    img = cv2.imread(image_path)
    if img is None:
        raise ValueError(f"Could not load image: {image_path}")

    # 1. Grayscale
    gray = cv2.cvtColor(img, cv2.COLOR_BGR2GRAY)
    
    # 2. Blur (Noise reduction)
    blur = cv2.GaussianBlur(gray, (5, 5), 0)
    
    # 3. Thresholding
    # Use Otsu's binarization to find optimal threshold
    # Assumption: Background is usually the dominant color at the borders.
    
    # Sample corners
    height, width = gray.shape
    corners = [
        gray[0, 0], gray[0, width-1],
        gray[height-1, 0], gray[height-1, width-1]
    ]
    avg_corner_brightness = np.mean(corners)
    
    threshold_type = cv2.THRESH_BINARY + cv2.THRESH_OTSU
    if avg_corner_brightness > 127:
        # Bright background, dark road -> Invert to make road white
        threshold_type = cv2.THRESH_BINARY_INV + cv2.THRESH_OTSU
        
    _, thresh = cv2.threshold(blur, 0, 255, threshold_type)
    
    # 4. Advanced Noise Removal (Connected Components)
    
    # First, perform morphological opening to separate road from nearby noise (objects/trees)
    kernel = np.ones((5, 5), np.uint8)
    opened = cv2.morphologyEx(thresh, cv2.MORPH_OPEN, kernel, iterations=2)
    
    # Find Connected Components
    # connectivity=8 checks all 8 neighbors
    num_labels, labels, stats, centroids = cv2.connectedComponentsWithStats(opened, connectivity=8)
    
    # Identify the largest component (excluding background label 0)
    # stats[:, 4] is the Area (cv2.CC_STAT_AREA)
    if num_labels > 1:
        # Find label with max area excluding 0
        areas = stats[1:, cv2.CC_STAT_AREA] # Exclude background
        max_label = np.argmax(areas) + 1 # Add 1 back because we sliced
        
        # Create mask for only the largest component
        road_mask = np.zeros_like(opened)
        road_mask[labels == max_label] = 255
    else:
        # Fallback if only background exists (e.g. empty image)
        road_mask = opened

    # 5. Final Cleanup (Morphological Closing)
    # Close small holes inside the road
    # Use Elliptical kernel for smoother edges
    large_kernel = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (9, 9))
    processed = cv2.morphologyEx(road_mask, cv2.MORPH_CLOSE, large_kernel, iterations=2)
    
    # 6. Smoothing (Gaussian Blur + Threshold)
    # This reduces jagged edges
    processed = cv2.GaussianBlur(processed, (9, 9), 0)
    _, processed = cv2.threshold(processed, 127, 255, cv2.THRESH_BINARY)
    
    # Generate Output Path
    if output_path is None:
        directory, filename = os.path.split(image_path)
        name, ext = os.path.splitext(filename)
        output_filename = f"processed_{name}.png"
        output_path = os.path.join(directory, output_filename)
        
    # Save
    cv2.imwrite(output_path, processed)
    print(f"Processed track saved to: {output_path}")
    
    return output_path

if __name__ == "__main__":
    import argparse
    parser = argparse.ArgumentParser(description="Process track image")
    parser.add_argument("image", help="Path to input image")
    parser.add_argument("--out", help="Path to output image", default=None)
    args = parser.parse_args()
    
    try:
        process_track(args.image, args.out)
    except Exception as e:
        print(f"Error: {e}")
