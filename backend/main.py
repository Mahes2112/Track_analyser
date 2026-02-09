from fastapi import FastAPI, UploadFile, File, BackgroundTasks
from fastapi.responses import JSONResponse, StreamingResponse, FileResponse
from fastapi.middleware.cors import CORSMiddleware
import shutil
import os
import sys

# Add project root to sys.path to allow importing PyCar modules
sys.path.append(os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))

from backend.training_manager import TrainingManager

app = FastAPI()

# CORS
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Directories
UPLOAD_DIR = "uploads"
os.makedirs(UPLOAD_DIR, exist_ok=True)

# Training Manager Singleton
manager = TrainingManager()

@app.get("/")
def read_root():
    return {"status": "CarAI Backend Running"}

@app.post("/api/upload")
async def upload_track(file: UploadFile = File(...)):
    file_location = os.path.join(UPLOAD_DIR, "track_original.png") # Force PNG or keep ext
    with open(file_location, "wb+") as file_object:
        shutil.copyfileobj(file.file, file_object)
    return {"filename": "track_original.png"}

@app.post("/api/process")
async def process_track():
    from src.track_processor import process_track
    input_path = os.path.join(UPLOAD_DIR, "track_original.png")
    output_path = os.path.join(UPLOAD_DIR, "track_processed.png")
    
    if not os.path.exists(input_path):
        return JSONResponse(status_code=400, content={"error": "No track uploaded"})
        
    try:
        processed_file = process_track(input_path, output_path)
        return {"processed_file": "track_processed.png"}
    except Exception as e:
        return JSONResponse(status_code=500, content={"error": str(e)})

@app.get("/api/processed-track")
def get_processed_track():
    path = os.path.join(UPLOAD_DIR, "track_processed.png")
    if os.path.exists(path):
        return FileResponse(path, media_type="image/png", filename="processed_track.png")
    return JSONResponse(status_code=404, content={"error": "Processed track not found"})

@app.get("/api/original-track")
def get_original_track():
    path = os.path.join(UPLOAD_DIR, "track_original.png")
    if os.path.exists(path):
        return FileResponse(path, media_type="image/png", filename="original_track.png")
    return JSONResponse(status_code=404, content={"error": "Original track not found"})

@app.get("/api/best-lap-path")
def get_best_lap_path():
    path = os.path.join(UPLOAD_DIR, "best_lap_path.json")
    if os.path.exists(path) and os.path.getsize(path) > 0:
        return FileResponse(path, media_type="application/json", filename="best_lap_path.json")
    return JSONResponse(status_code=404, content={"error": "No best lap path found"})

@app.get("/api/best-lap-image")
def get_best_lap_image():
    path = os.path.join(UPLOAD_DIR, "best_lap_frame.jpg")
    if os.path.exists(path):
        return FileResponse(path)
    return JSONResponse(status_code=404, content={"error": "Not found"})

@app.post("/api/start")
def start_training(background_tasks: BackgroundTasks):
    if manager.is_running:
        return {"status": "Already running"}
    
    # Use processed track if exists, else original, else default
    track_path = None
    processed = os.path.join(UPLOAD_DIR, "track_processed.png")
    original = os.path.join(UPLOAD_DIR, "track_original.png")
    
    if os.path.exists(processed):
        track_path = os.path.abspath(processed)
    elif os.path.exists(original):
        track_path = os.path.abspath(original)
    
    # Start in background thread
    background_tasks.add_task(manager.start_training, track_path)
    return {"status": "Training started", "track": track_path}

@app.post("/api/stop")
def stop_training():
    manager.stop_training()
    return {"status": "Stopping..."}

@app.get("/api/status")
def get_status():
    return manager.get_status()

@app.get("/api/stream")
def video_feed():
    def iterfile():  
        while True:
            frame = manager.get_frame()
            if frame:
                yield (b'--frame\r\n'
                       b'Content-Type: image/jpeg\r\n\r\n' + frame + b'\r\n')
            else:
                # Yield empty or wait
                import time
                time.sleep(0.1)
                
    return StreamingResponse(iterfile(), media_type="multipart/x-mixed-replace; boundary=frame")

@app.get("/api/best-lap-overlay")
def get_best_lap_overlay():
    import cv2
    import numpy as np
    import json
    
    # Paths
    path_file = os.path.join(UPLOAD_DIR, "best_lap_path.json")
    
    # Check if path file exists and has content
    if not os.path.exists(path_file) or os.path.getsize(path_file) == 0:
        return JSONResponse(status_code=404, content={"error": "No best lap path found or file empty"})

    # Prefer processed track for context, but original is fine too
    track_path = os.path.join(UPLOAD_DIR, "track_original.png")
    if os.path.exists(os.path.join(UPLOAD_DIR, "track_processed.png")):
         # track_path = os.path.join(UPLOAD_DIR, "track_processed.png")
         # Keep original as background for better visuals
         pass
         
    try:
        # Load Track Image
        if os.path.exists(track_path):
            img = cv2.imread(track_path)
        else:
            # Fallback to white canvas if no track image
            img = np.zeros((800, 1500, 3), np.uint8) + 255
            
        if img is None:
             return JSONResponse(status_code=500, content={"error": "Failed to load track image"})
             
        # Load Path Data with JSON error handling
        try:
            with open(path_file, "r") as f:
                path_data = json.load(f)
        except json.JSONDecodeError:
            return JSONResponse(status_code=404, content={"error": "Invalid JSON in best lap path"})
            
        # Draw Polyline
        if path_data and len(path_data) > 1:
            points = np.array(path_data, np.int32)
            points = points.reshape((-1, 1, 2))
            
            # Draw Green Line (BGR: 0, 255, 0), Thickness 3
            cv2.polylines(img, [points], False, (0, 255, 0), 3, cv2.LINE_AA)
            
        # Save Overlay (Overwrite previous)
        overlay_path = os.path.join(UPLOAD_DIR, "best_lap_overlay.png")
        cv2.imwrite(overlay_path, img)
        
        return FileResponse(overlay_path)
        
    except Exception as e:
        print(f"Overlay generation error: {e}")
        return JSONResponse(status_code=500, content={"error": str(e)})

@app.post("/api/save-edited-track")
async def save_edited_track(file: UploadFile = File(...)):
    try:
        # 1. Save Edited Track (Overwrite processed)
        file_location = os.path.join(UPLOAD_DIR, "track_processed.png")
        with open(file_location, "wb+") as file_object:
            shutil.copyfileobj(file.file, file_object)
            
        # 2. Reset Best Lap Records (Critical)
        files_to_remove = [
            "best_lap_path.json",
            "best_lap_time.txt",
            "best_lap_frame.jpg",
            "best_lap_overlay.png"
        ]
        
        for fname in files_to_remove:
            path = os.path.join(UPLOAD_DIR, fname)
            if os.path.exists(path):
                try:
                    os.remove(path)
                except Exception as e:
                    print(f"Failed to delete {fname}: {e}")
                    
        # Also limit best lap time in memory? 
        # The TrainingManager is separate, but we should probably restart it or signal it.
        # Ideally user stops training before editing.
        
        return {"status": "Track updated and records reset"}
        
    except Exception as e:
        return JSONResponse(status_code=500, content={"error": str(e)})
