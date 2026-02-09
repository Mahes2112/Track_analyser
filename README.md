# Car AI Dashboard

A reinforcement learning project where AI learns to drive using NEAT (NeuroEvolution of Augmenting Topologies).
This project includes a Python backend (FastAPI) for simulation and a Next.js frontend for visualization and control.

## Project Structure

- **backend/**: FastAPI application handling simulation control and API endpoints.
- **frontend/**: Next.js dashboard for real-time viewing and track editing.
- **src/**: Core simulation logic (track loading, processing, etc.).
- **uploads/**: Stores track images, best lap data, and overlays.
- **PyCar.py**: Main simulation script (executed by backend).

## Requirements

- Python 3.8+
- Node.js & npm/pnpm

## Installation

1.  **Backend Dependencies**:
    ```bash
    pip install fastapi uvicorn pygame neat-python opencv-python numpy
    ```

2.  **Frontend Dependencies**:
    ```bash
    cd frontend
    npm install
    ```

## Usage

### 1. Start the Backend
Run from the root directory:
```bash
python -m uvicorn backend.main:app --reload --port 8000
```
The backend API needs to run from the root so it can access `PyCar.py` and `src/`.

### 2. Start the Frontend
In a new terminal:
```bash
cd frontend
npm run dev
```
Open [http://localhost:3000](http://localhost:3000) in your browser.

## Features
- **Upload Track**: Upload any track image (black background, white road recommended).
- **Track Editor**: Fix or modify the track mask directly in the browser.
- **Training**: Start/Stop AI training.
- **Visualization**: View real-time training stream and best lap overlay.
