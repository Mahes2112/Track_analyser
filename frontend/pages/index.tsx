import React, { useState, useEffect, useRef } from 'react';
import axios from 'axios';
import Head from 'next/head';
import dynamic from 'next/dynamic';

const TrackEditor = dynamic(() => import('../components/TrackEditor'), { ssr: false });

// API Base URL
const API_URL = "http://localhost:8000/api";

type LogMessage = {
    time: string;
    msg: string;
};

export default function Home() {
    const [status, setStatus] = useState<any>(null);
    const [loading, setLoading] = useState(false);
    const [isTraining, setIsTraining] = useState(false);
    const [originalImage, setOriginalImage] = useState<string | null>(null);
    const [processedImage, setProcessedImage] = useState<string | null>(null);
    const [showEditor, setShowEditor] = useState(false);
    const [uploadFile, setUploadFile] = useState<File | null>(null);
    const [logs, setLogs] = useState<LogMessage[]>([]);
    const logsEndRef = useRef<HTMLDivElement>(null);

    // Poll status
    useEffect(() => {
        const interval = setInterval(async () => {
            try {
                const res = await axios.get(`${API_URL}/status`);
                setStatus(res.data);
                const wasTraining = isTraining;
                setIsTraining(res.data.running);

                // Log state changes can be added here if needed
            } catch (e) {
                // console.error("Status poll failed", e);
            }
        }, 500); // Fast poll
        return () => clearInterval(interval);
    }, []); // Remove dependency on isTraining to avoid re-subscription loops

    // Auto-scroll logs
    useEffect(() => {
        logsEndRef.current?.scrollIntoView({ behavior: "smooth" });
    }, [logs]);

    const addLog = (msg: string) => {
        const time = new Date().toLocaleTimeString();
        setLogs(prev => [...prev.slice(-50), { time, msg }]); // Keep last 50
    };

    const handleUpload = async () => {
        if (!uploadFile) return;
        const formData = new FormData();
        formData.append("file", uploadFile);
        try {
            setLoading(true);
            addLog(`Uploading ${uploadFile.name}...`);
            await axios.post(`${API_URL}/upload`, formData);
            setOriginalImage(URL.createObjectURL(uploadFile));

            addLog("Processing track...");
            // Auto process
            await axios.post(`${API_URL}/process`);
            setProcessedImage(`${API_URL}/processed-track?t=${Date.now()}`);
            addLog("Track processed successfully.");
        } catch (e) {
            addLog("Error: Upload/Process failed.");
            alert("Upload/Process failed");
        } finally {
            setLoading(false);
        }
    };

    const startTraining = async () => {
        try {
            addLog("Starting training...");
            await axios.post(`${API_URL}/start`);
            addLog("Training started.");
        } catch (e: any) {
            addLog(`Error starting: ${e.message}`);
        }
    };

    const stopTraining = async () => {
        try {
            addLog("Stopping training...");
            await axios.post(`${API_URL}/stop`);
            addLog("Stop signal sent.");
        } catch (e: any) {
            addLog(`Error stopping: ${e.message}`);
        }
    };

    const saveEditedTrack = async (blob: Blob) => {
        const formData = new FormData();
        formData.append('file', blob, 'track_processed.png');

        try {
            await axios.post(`${API_URL}/save-edited-track`, formData);
            addLog("Track saved and records reset!");
            setShowEditor(false);
            setProcessedImage(`${API_URL}/processed-track?t=${Date.now()}`); // Force refresh
        } catch (error) {
            console.error("Save failed", error);
            addLog("Failed to save edited track");
            alert("Failed to save track");
        }
    };

    return (
        <div className="min-h-screen bg-dark-900 text-white font-sans selection:bg-blue-500 selection:text-white">
            <Head>
                <title>NEAT Car AI</title>
            </Head>

            {showEditor && processedImage && (
                <TrackEditor
                    processedTrackUrl={processedImage}
                    originalTrackUrl={`${API_URL}/original-track`}
                    onSave={saveEditedTrack}
                    onCancel={() => setShowEditor(false)}
                />
            )}

            {/* Navbar */}
            <nav className="border-b border-dark-700 bg-dark-800/50 backdrop-blur-md sticky top-0 z-50">
                <div className="max-w-7xl mx-auto px-6 h-16 flex items-center justify-between">
                    <div className="flex items-center gap-3">
                        <div className="w-3 h-8 bg-gradient-to-b from-blue-500 to-purple-600 rounded-sm"></div>
                        <h1 className="text-xl font-bold tracking-tight">NEAT Car AI <span className="text-dark-700 mx-2">/</span> Dashboard</h1>
                    </div>
                    <div className="flex items-center gap-4">
                        <div className={`flex items-center gap-2 px-3 py-1 rounded-full text-xs font-mono border ${isTraining ? 'border-green-500/30 bg-green-500/10 text-green-400' : 'border-red-500/30 bg-red-500/10 text-red-400'}`}>
                            <div className={`w-2 h-2 rounded-full ${isTraining ? 'bg-green-500 animate-pulse' : 'bg-red-500'}`}></div>
                            {isTraining ? "SYSTEM ONLINE" : "SYSTEM IDLE"}
                        </div>
                    </div>
                </div>
            </nav>

            <main className="max-w-7xl mx-auto px-6 py-8">
                <div className="grid grid-cols-12 gap-6">

                    {/* LEFT COLUMN: Controls & Track (4 cols) */}
                    <div className="col-span-12 lg:col-span-4 space-y-6">

                        {/* 1. Track Management */}
                        <div className="bg-dark-800 rounded-xl border border-dark-700 p-5 shadow-lg">
                            <h2 className="text-sm font-semibold text-gray-400 uppercase tracking-wider mb-4 flex items-center gap-2">
                                <svg className="w-4 h-4 text-blue-500" fill="none" stroke="currentColor" viewBox="0 0 24 24"><path strokeLinecap="round" strokeLinejoin="round" strokeWidth="2" d="M9 20l-5.447-2.724A1 1 0 013 16.382V5.618a1 1 0 011.447-.894L9 7m0 13l6-3m-6 3V7m6 10l4.553 2.276A1 1 0 0121 18.382V7.618a1 1 0 01-1.447-.894L15 7m0 13V7m0 0L9 7" /></svg>
                                Track Configuration
                            </h2>

                            <div className="space-y-4">
                                <div className="relative group">
                                    <input
                                        type="file"
                                        accept="image/*"
                                        onChange={(e) => setUploadFile(e.target.files?.[0] || null)}
                                        className="block w-full text-sm text-gray-400 
                                    file:mr-4 file:py-2.5 file:px-4 
                                    file:rounded-lg file:border-0 
                                    file:text-xs file:font-semibold 
                                    file:bg-dark-700 file:text-blue-400 
                                    hover:file:bg-dark-600 transition cursor-pointer"
                                    />
                                </div>

                                <button
                                    onClick={handleUpload}
                                    disabled={loading || !uploadFile}
                                    className="w-full bg-blue-600 hover:bg-blue-500 text-white py-2.5 rounded-lg font-medium text-sm transition disabled:opacity-50 disabled:cursor-not-allowed flex items-center justify-center gap-2"
                                >
                                    {loading ? (
                                        <><svg className="animate-spin h-4 w-4 text-white" fill="none" viewBox="0 0 24 24"><circle className="opacity-25" cx="12" cy="12" r="10" stroke="currentColor" strokeWidth="4"></circle><path className="opacity-75" fill="currentColor" d="M4 12a8 8 0 018-8V0C5.373 0 0 5.373 0 12h4zm2 5.291A7.962 7.962 0 014 12H0c0 3.042 1.135 5.824 3 7.938l3-2.647z"></path></svg> Processing...</>
                                    ) : (
                                        "Upload & Process Track"
                                    )}
                                </button>

                                <button
                                    onClick={() => setShowEditor(true)}
                                    disabled={!processedImage || isTraining || loading}
                                    className="w-full mt-2 bg-indigo-600 hover:bg-indigo-500 disabled:opacity-30 disabled:grayscale text-white py-2.5 rounded-lg font-medium text-sm transition shadow-lg shadow-indigo-900/20 flex items-center justify-center gap-2"
                                    title={isTraining ? "Stop training to edit" : "Edit Track Mask"}
                                >
                                    <span>🖌️</span> Edit Processed Track
                                </button>

                                {/* Previews */}
                                <div className="grid grid-cols-2 gap-3 mt-4">
                                    <div className="aspect-square bg-dark-900 rounded-lg border border-dark-700 relative overflow-hidden group">
                                        {originalImage ? (
                                            <img src={originalImage} className="w-full h-full object-cover" />
                                        ) : (
                                            <div className="w-full h-full flex items-center justify-center text-dark-700 text-xs text-center p-2">No Original</div>
                                        )}
                                    </div>
                                    <div className="aspect-square bg-dark-900 rounded-lg border border-dark-700 relative overflow-hidden group">
                                        {processedImage ? (
                                            <img src={processedImage} className="w-full h-full object-cover" />
                                        ) : (
                                            <div className="w-full h-full flex items-center justify-center text-dark-700 text-xs text-center p-2">No Processed</div>
                                        )}
                                    </div>
                                </div>
                            </div>
                        </div>

                        {/* 2. Simulation Controls */}
                        <div className="bg-dark-800 rounded-xl border border-dark-700 p-5 shadow-lg">
                            <h2 className="text-sm font-semibold text-gray-400 uppercase tracking-wider mb-4 flex items-center gap-2">
                                <svg className="w-4 h-4 text-purple-500" fill="none" stroke="currentColor" viewBox="0 0 24 24"><path strokeLinecap="round" strokeLinejoin="round" strokeWidth="2" d="M13 10V3L4 14h7v7l9-11h-7z" /></svg>
                                Simulation Control
                            </h2>

                            <div className="grid grid-cols-2 gap-3">
                                <button
                                    onClick={startTraining}
                                    disabled={isTraining}
                                    className="bg-emerald-600 hover:bg-emerald-500 text-white py-4 rounded-xl font-bold text-sm uppercase tracking-wide transition shadow-lg shadow-emerald-900/20 disabled:opacity-30 disabled:grayscale"
                                >
                                    Start Training
                                </button>
                                <button
                                    onClick={stopTraining}
                                    disabled={!isTraining}
                                    className="bg-rose-600 hover:bg-rose-500 text-white py-4 rounded-xl font-bold text-sm uppercase tracking-wide transition shadow-lg shadow-rose-900/20 disabled:opacity-30 disabled:grayscale"
                                >
                                    Stop Training
                                </button>
                            </div>
                        </div>

                        {/* 3. Best Lap Preview */}
                        <div className="bg-dark-800 rounded-xl border border-dark-700 p-5 shadow-lg">
                            <h2 className="text-sm font-semibold text-gray-400 uppercase tracking-wider mb-4">Best Lap Capture</h2>
                            <div className="aspect-video bg-black rounded-lg border border-dark-700 overflow-hidden relative group">
                                {(status?.best_lap_time > 0 && status?.best_lap_time !== Infinity) ? (
                                    <img
                                        src={`${API_URL}/best-lap-overlay?t=${Math.floor(Date.now() / 3000)}`} // Refresh every 3s
                                        className="w-full h-full object-contain"
                                        alt="Best Lap Overlay"
                                        onError={(e) => {
                                            (e.target as HTMLImageElement).style.display = 'none';
                                        }}
                                    />
                                ) : (
                                    <div className="w-full h-full flex items-center justify-center text-gray-600 text-xs text-center p-4">
                                        No best lap record yet
                                    </div>
                                )}
                            </div>
                        </div>

                        {/* 3. Downloads */}
                        <div className="bg-dark-800 rounded-xl border border-dark-700 p-5 shadow-lg">
                            <h2 className="text-sm font-semibold text-gray-400 uppercase tracking-wider mb-4">Downloads</h2>
                            <div className="flex flex-col gap-2">
                                <a href={`${API_URL}/best-lap-path`} download="best_lap_path.json" className="bg-dark-700 hover:bg-dark-600 text-gray-300 px-4 py-2 rounded-lg text-sm flex justify-between items-center transition">
                                    <span>Best Lap Path (JSON)</span>
                                    <svg className="w-4 h-4" fill="none" stroke="currentColor" viewBox="0 0 24 24"><path strokeLinecap="round" strokeLinejoin="round" strokeWidth="2" d="M4 16v1a3 3 0 003 3h10a3 3 0 003-3v-1m-4-4l-4 4m0 0l-4-4m4 4V4" /></svg>
                                </a>
                                <a href={`${API_URL}/processed-track`} download="processed_track.png" className="bg-dark-700 hover:bg-dark-600 text-gray-300 px-4 py-2 rounded-lg text-sm flex justify-between items-center transition">
                                    <span>Processed Track (PNG)</span>
                                    <svg className="w-4 h-4" fill="none" stroke="currentColor" viewBox="0 0 24 24"><path strokeLinecap="round" strokeLinejoin="round" strokeWidth="2" d="M4 16v1a3 3 0 003 3h10a3 3 0 003-3v-1m-4-4l-4 4m0 0l-4-4m4 4V4" /></svg>
                                </a>
                            </div>
                        </div>

                    </div>

                    {/* CENTER/RIGHT COLUMN: Stream & Stats (8 cols) */}
                    <div className="col-span-12 lg:col-span-8 flex flex-col gap-6">

                        {/* 1. Live Stats Grid */}
                        <div className="grid grid-cols-2 md:grid-cols-4 gap-4">
                            <StatCard label="Generation" value={status?.generation || 0} icon={
                                <svg className="w-5 h-5 text-blue-400" fill="none" stroke="currentColor" viewBox="0 0 24 24"><path strokeLinecap="round" strokeLinejoin="round" strokeWidth="2" d="M19.428 15.428a2 2 0 00-1.022-.547l-2.384-.477a6 6 0 00-3.86.517l-.318.158a6 6 0 01-3.86.517L6.05 15.21a2 2 0 00-1.806.547M8 4h8l-1 1v5.172a2 2 0 00.586 1.414l5 5c1.26 1.26.367 3.414-1.415 3.414H4.828c-1.782 0-2.674-2.154-1.414-3.414l5-5A2 2 0 009 10.172V5L8 4z" /></svg>
                            } />
                            <StatCard label="Alive Cars" value={status?.alive || 0} icon={
                                <svg className="w-5 h-5 text-green-400" fill="none" stroke="currentColor" viewBox="0 0 24 24"><path strokeLinecap="round" strokeLinejoin="round" strokeWidth="2" d="M17 20h5v-2a3 3 0 00-5.356-1.857M17 20H7m10 0v-2c0-.656-.126-1.283-.356-1.857M7 20H2v-2a3 3 0 015.356-1.857M7 20v-2c0-.656.126-1.283.356-1.857m0 0a5.002 5.002 0 019.288 0M15 7a3 3 0 11-6 0 3 3 0 016 0zm6 3a2 2 0 11-4 0 2 2 0 014 0zM7 10a2 2 0 11-4 0 2 2 0 014 0z" /></svg>
                            } />
                            <StatCard label="Best Lap" value={`${(status?.best_lap_time || 0).toFixed(3)}s`} color="text-yellow-400" icon={
                                <svg className="w-5 h-5 text-yellow-400" fill="none" stroke="currentColor" viewBox="0 0 24 24"><path strokeLinecap="round" strokeLinejoin="round" strokeWidth="2" d="M12 8v4l3 3m6-3a9 9 0 11-18 0 9 9 0 0118 0z" /></svg>
                            } />
                            <StatCard label="FPS" value={status?.fps || 0} icon={
                                <svg className="w-5 h-5 text-purple-400" fill="none" stroke="currentColor" viewBox="0 0 24 24"><path strokeLinecap="round" strokeLinejoin="round" strokeWidth="2" d="M9 19v-6a2 2 0 00-2-2H5a2 2 0 00-2 2v6a2 2 0 002 2h2a2 2 0 002-2zm0 0V9a2 2 0 012-2h2a2 2 0 012 2v10m-6 0a2 2 0 002 2h2a2 2 0 002-2m0 0V5a2 2 0 012-2h2a2 2 0 012 2v14a2 2 0 01-2 2h-2a2 2 0 01-2-2z" /></svg>
                            } />
                        </div>

                        {/* 2. Live Stream Player */}
                        <div className="bg-black rounded-2xl border border-dark-700 shadow-2xl relative overflow-hidden aspect-video flex items-center justify-center group">
                            {/* Grid Pattern Background */}
                            <div className="absolute inset-0 opacity-10"
                                style={{ backgroundImage: 'linear-gradient(#333 1px, transparent 1px), linear-gradient(90deg, #333 1px, transparent 1px)', backgroundSize: '40px 40px' }}
                            ></div>

                            {isTraining ? (
                                <img
                                    src={`${API_URL}/stream`}
                                    className="absolute inset-0 w-full h-full object-contain z-10"
                                    alt="Live Stream"
                                />
                            ) : (
                                <div className="text-center z-10 flex flex-col items-center gap-4">
                                    <div className="w-16 h-16 rounded-full bg-dark-800 border border-dark-600 flex items-center justify-center mb-2">
                                        <svg className="w-8 h-8 text-gray-600" fill="none" stroke="currentColor" viewBox="0 0 24 24"><path strokeLinecap="round" strokeLinejoin="round" strokeWidth="2" d="M18.364 18.364A9 9 0 005.636 5.636m12.728 12.728A9 9 0 015.636 5.636m12.728 12.728L5.636 5.636" /></svg>
                                    </div>
                                    <div>
                                        <h3 className="text-xl font-bold text-gray-300">Signal Offline</h3>
                                        <p className="text-gray-500 text-sm mt-1">Start training to establish visual feed</p>
                                    </div>
                                    <button onClick={startTraining} className="mt-2 px-6 py-2 bg-dark-700 hover:bg-dark-600 rounded-full border border-dark-600 text-sm font-medium transition cursor-pointer">
                                        Initialize System
                                    </button>
                                </div>
                            )}

                            {/* Overlay Badges */}
                            {isTraining && (
                                <div className="absolute top-4 right-4 z-20 flex gap-2">
                                    <span className="px-2 py-1 bg-black/60 backdrop-blur text-xs font-mono rounded border border-white/10 text-white shadow-lg">
                                        LIVE
                                    </span>
                                </div>
                            )}
                        </div>

                        {/* 3. Log Terminal */}
                        <div className="bg-[#0c0c0c] rounded-xl border border-dark-700 shadow-lg flex flex-col h-64 overflow-hidden">
                            <div className="bg-dark-800 px-4 py-2 border-b border-dark-700 flex items-center justify-between">
                                <div className="flex items-center gap-2">
                                    <div className="w-3 h-3 rounded-full bg-red-500/20 border border-red-500/50"></div>
                                    <div className="w-3 h-3 rounded-full bg-yellow-500/20 border border-yellow-500/50"></div>
                                    <div className="w-3 h-3 rounded-full bg-green-500/20 border border-green-500/50"></div>
                                    <span className="ml-2 text-xs font-mono text-gray-500 uppercase">System Logs</span>
                                </div>
                                <button onClick={() => setLogs([])} className="text-xs text-gray-600 hover:text-gray-400">Clear</button>
                            </div>
                            <div className="p-4 overflow-y-auto font-mono text-xs space-y-1 flex-1 custom-scrollbar">
                                <p className="text-gray-500">{">"} Log stream initialized...</p>
                                {logs.map((log, i) => (
                                    <p key={i} className="flex gap-3">
                                        <span className="text-gray-600 shrink-0">[{log.time}]</span>
                                        <span className="text-green-500/90">{">"} {log.msg}</span>
                                    </p>
                                ))}
                                <div ref={logsEndRef} />
                            </div>
                        </div>

                    </div>

                </div>
            </main>
        </div>
    );
}

// Stats Component
function StatCard({ label, value, icon, color = "text-white" }: { label: string, value: string | number, icon: any, color?: string }) {
    return (
        <div className="bg-dark-800 p-4 rounded-xl border border-dark-700 shadow flex items-center gap-4">
            <div className={`p-3 rounded-lg bg-dark-900 border border-dark-700`}>
                {icon}
            </div>
            <div>
                <p className="text-xs font-medium text-gray-500 uppercase tracking-widest">{label}</p>
                <p className={`text-2xl font-bold font-mono mt-0.5 ${color}`}>{value}</p>
            </div>
        </div>
    );
}
