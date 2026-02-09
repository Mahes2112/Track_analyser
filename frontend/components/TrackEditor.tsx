import React, { useRef, useEffect, useState } from 'react';

interface TrackEditorProps {
    processedTrackUrl: string;
    originalTrackUrl: string;
    onSave: (blob: Blob) => void;
    onCancel: () => void;
}

export default function TrackEditor({ processedTrackUrl, originalTrackUrl, onSave, onCancel }: TrackEditorProps) {
    const canvasRef = useRef<HTMLCanvasElement>(null);
    const [ctx, setCtx] = useState<CanvasRenderingContext2D | null>(null);
    const [isDrawing, setIsDrawing] = useState(false);
    const [brushSize, setBrushSize] = useState(20);
    const [tool, setTool] = useState<'brush' | 'eraser'>('brush'); // brush = white, eraser = black
    const [originalOpacity, setOriginalOpacity] = useState(0.3);
    const [showGrid, setShowGrid] = useState(false);

    // Undo Stack
    const [history, setHistory] = useState<ImageData[]>([]);
    const [historyStep, setHistoryStep] = useState(-1);

    useEffect(() => {
        const canvas = canvasRef.current;
        if (!canvas) return;

        const context = canvas.getContext('2d', { willReadFrequently: true });
        if (!context) return;
        setCtx(context);

        // Load Processed Track
        const img = new Image();
        img.src = processedTrackUrl;
        img.crossOrigin = "Anonymous";
        img.onload = () => {
            canvas.width = img.width;
            canvas.height = img.height;
            context.drawImage(img, 0, 0);
            saveState(); // Initial state
        };
    }, [processedTrackUrl]);

    const saveState = () => {
        if (!canvasRef.current || !ctx) return;
        const state = ctx.getImageData(0, 0, canvasRef.current.width, canvasRef.current.height);

        // Remove future states if we are in middle of stack
        const newHistory = history.slice(0, historyStep + 1);
        newHistory.push(state);

        // Limit stack size? 20?
        if (newHistory.length > 20) newHistory.shift();

        setHistory(newHistory);
        setHistoryStep(newHistory.length - 1);
    };

    const undo = () => {
        if (historyStep > 0 && ctx) {
            const prev = history[historyStep - 1];
            ctx.putImageData(prev, 0, 0);
            setHistoryStep(historyStep - 1);
        }
    };

    const redo = () => {
        if (historyStep < history.length - 1 && ctx) {
            const next = history[historyStep + 1];
            ctx.putImageData(next, 0, 0);
            setHistoryStep(historyStep + 1);
        }
    };

    const startDrawing = (e: React.MouseEvent<HTMLCanvasElement>) => {
        setIsDrawing(true);
        draw(e);
    };

    const stopDrawing = () => {
        if (isDrawing) {
            setIsDrawing(false);
            if (ctx) ctx.beginPath(); // Reset path
            saveState();
        }
    };

    const draw = (e: React.MouseEvent<HTMLCanvasElement>) => {
        if (!isDrawing || !ctx || !canvasRef.current) return;

        // Mouse relative to canvas
        const rect = canvasRef.current.getBoundingClientRect();
        const scaleX = canvasRef.current.width / rect.width;
        const scaleY = canvasRef.current.height / rect.height;

        const x = (e.clientX - rect.left) * scaleX;
        const y = (e.clientY - rect.top) * scaleY;

        ctx.lineWidth = brushSize;
        ctx.lineCap = 'round';
        ctx.lineJoin = 'round';

        if (tool === 'brush') {
            ctx.strokeStyle = 'white';
        } else {
            ctx.strokeStyle = 'black';
        }

        ctx.lineTo(x, y);
        ctx.stroke();
        ctx.beginPath();
        ctx.moveTo(x, y);
    };

    const handleSave = () => {
        if (!canvasRef.current) return;
        canvasRef.current.toBlob((blob) => {
            if (blob) onSave(blob);
        }, 'image/png');
    };

    // reset to original processed track
    const reset = () => {
        if (!canvasRef.current || !ctx) return;
        const img = new Image();
        img.src = processedTrackUrl;
        img.crossOrigin = "Anonymous";
        img.onload = () => {
            ctx.drawImage(img, 0, 0);
            saveState();
        };
    };

    return (
        <div className="fixed inset-0 z-50 bg-black/90 flex flex-col p-4 animate-in fade-in duration-200">
            {/* Header */}
            <div className="flex justify-between items-center mb-4 bg-dark-800 p-4 rounded-xl border border-dark-700">
                <h2 className="text-xl font-bold text-white flex items-center gap-2">
                    <span className="text-2xl">🖌️</span> Track Editor
                </h2>
                <div className="flex gap-3">
                    <button onClick={onCancel} className="px-4 py-2 text-gray-400 hover:text-white transition">Cancel</button>
                    <button onClick={handleSave} className="bg-emerald-600 hover:bg-emerald-500 text-white px-6 py-2 rounded-lg font-bold shadow-lg shadow-emerald-900/20 transition">
                        Save Changes
                    </button>
                </div>
            </div>

            <div className="flex-1 flex gap-4 overflow-hidden">
                {/* Visual Editor Area */}
                <div className="flex-1 relative bg-dark-900 rounded-xl border border-dark-700 overflow-auto flex items-center justify-center p-4">
                    {/* Original Track Underlay */}
                    <img
                        src={originalTrackUrl}
                        className="absolute top-1/2 left-1/2 -translate-x-1/2 -translate-y-1/2 object-contain pointer-events-none"
                        style={{ opacity: originalOpacity, maxWidth: 'none', maxHeight: 'none' }} // Size must match canvas? Wait.
                    // Actually, simpler to just draw user canvas. The underlay needs to match dimensions exactly. 
                    // Let's assume processed track has same dims as original.
                    />

                    <canvas
                        ref={canvasRef}
                        onMouseDown={startDrawing}
                        onMouseUp={stopDrawing}
                        onMouseMove={draw}
                        onMouseLeave={stopDrawing}
                        className="relative z-10 border border-dark-600 shadow-2xl cursor-crosshair"
                        style={{
                            // This ensures it scales visually but internal resolution is preserved
                            maxWidth: '100%',
                            maxHeight: '100%',
                            backgroundImage: showGrid ? 'linear-gradient(#333 1px, transparent 1px), linear-gradient(90deg, #333 1px, transparent 1px)' : 'none',
                            backgroundSize: '20px 20px'
                        }}
                    />
                </div>

                {/* Sidebar Tools */}
                <div className="w-80 bg-dark-800 rounded-xl border border-dark-700 p-6 flex flex-col gap-6 overflow-y-auto">

                    {/* Tools */}
                    <div>
                        <h3 className="text-gray-400 text-xs font-bold uppercase mb-3">Tools</h3>
                        <div className="grid grid-cols-2 gap-2">
                            <button
                                onClick={() => setTool('brush')}
                                className={`p-4 rounded-lg flex flex-col items-center gap-2 transition border ${tool === 'brush' ? 'bg-indigo-600 border-indigo-400 text-white' : 'bg-dark-700 border-transparent text-gray-400 hover:bg-dark-600'}`}
                            >
                                <span className="text-2xl">🖌️</span>
                                <span className="text-xs font-bold">Paint Road</span>
                            </button>
                            <button
                                onClick={() => setTool('eraser')}
                                className={`p-4 rounded-lg flex flex-col items-center gap-2 transition border ${tool === 'eraser' ? 'bg-indigo-600 border-indigo-400 text-white' : 'bg-dark-700 border-transparent text-gray-400 hover:bg-dark-600'}`}
                            >
                                <span className="text-2xl">🧹</span>
                                <span className="text-xs font-bold">Erase Road</span>
                            </button>
                        </div>
                    </div>

                    {/* Brush Size */}
                    <div>
                        <div className="flex justify-between mb-2">
                            <h3 className="text-gray-400 text-xs font-bold uppercase">Brush Size</h3>
                            <span className="text-xs text-indigo-400 font-mono">{brushSize}px</span>
                        </div>
                        <input
                            type="range" min="2" max="100" value={brushSize}
                            onChange={(e) => setBrushSize(parseInt(e.target.value))}
                            className="w-full h-2 bg-dark-700 rounded-lg appearance-none cursor-pointer accent-indigo-500"
                        />
                    </div>

                    {/* Overlay Control */}
                    <div>
                        <div className="flex justify-between mb-2">
                            <h3 className="text-gray-400 text-xs font-bold uppercase">Original Track Overlay</h3>
                            <span className="text-xs text-indigo-400 font-mono">{Math.round(originalOpacity * 100)}%</span>
                        </div>
                        <input
                            type="range" min="0" max="1" step="0.1" value={originalOpacity}
                            onChange={(e) => setOriginalOpacity(parseFloat(e.target.value))}
                            className="w-full h-2 bg-dark-700 rounded-lg appearance-none cursor-pointer accent-indigo-500"
                        />
                    </div>

                    {/* History */}
                    <div>
                        <h3 className="text-gray-400 text-xs font-bold uppercase mb-3">History</h3>
                        <div className="grid grid-cols-2 gap-2">
                            <button onClick={undo} disabled={historyStep <= 0} className="bg-dark-700 hover:bg-dark-600 text-white py-2 rounded-lg text-sm disabled:opacity-30">Undo</button>
                            <button onClick={redo} disabled={historyStep >= history.length - 1} className="bg-dark-700 hover:bg-dark-600 text-white py-2 rounded-lg text-sm disabled:opacity-30">Redo</button>
                        </div>
                    </div>

                    {/* Helpers */}
                    <div>
                        <h3 className="text-gray-400 text-xs font-bold uppercase mb-3">Helpers</h3>
                        <button onClick={() => setShowGrid(!showGrid)} className={`w-full py-2 rounded-lg text-sm mb-2 border ${showGrid ? 'bg-indigo-900 border-indigo-500 text-white' : 'bg-dark-700 border-dark-600 text-gray-400'}`}>
                            Toggle Grid
                        </button>
                        <button onClick={reset} className="w-full bg-rose-900/30 hover:bg-rose-900/50 text-rose-300 border border-rose-800 py-2 rounded-lg text-sm transition">
                            Reset to Original
                        </button>
                    </div>

                </div>
            </div>
        </div>
    );
}
