import React, { useState } from 'react';
import { Film, Download, FileText, ImageIcon, Music, Upload, Check, RefreshCw } from 'lucide-react';

export default function FinalVideoPanel({ project, backendUrl, onMusicUpload }) {
  const [uploading, setUploading] = useState(false);
  const [dragActive, setDragActive] = useState(false);

  const videoUrl = project.final_video_url ? `${backendUrl}${project.final_video_url}` : null;
  const srtUrl = project.final_subtitles_url ? `${backendUrl}${project.final_subtitles_url}` : null;
  const thUrl = project.thumbnail_url ? `${backendUrl}${project.thumbnail_url}` : null;

  const handleDrag = (e) => {
    e.preventDefault();
    e.stopPropagation();
    if (e.type === "dragenter" || e.type === "dragover") {
      setDragActive(true);
    } else if (e.type === "dragleave") {
      setDragActive(false);
    }
  };

  const handleDrop = async (e) => {
    e.preventDefault();
    e.stopPropagation();
    setDragActive(false);

    if (e.dataTransfer.files && e.dataTransfer.files[0]) {
      await uploadFile(e.dataTransfer.files[0]);
    }
  };

  const handleFileChange = async (e) => {
    if (e.target.files && e.target.files[0]) {
      await uploadFile(e.target.files[0]);
    }
  };

  const uploadFile = async (file) => {
    setUploading(true);
    try {
      await onMusicUpload(file);
    } catch (err) {
      alert("Failed to upload music: " + err.message);
    } finally {
      setUploading(false);
    }
  };

  return (
    <div className="grid grid-cols-1 lg:grid-cols-3 gap-6">
      {/* Video Player Box */}
      <div className="lg:col-span-2 bg-slate-900/60 border border-slate-800 rounded-2xl p-6 flex flex-col justify-between">
        <div>
          <h3 className="font-semibold text-lg text-slate-100 flex items-center gap-2 mb-4">
            <Film className="w-5 h-5 text-emerald-400" /> Compiled Video Output
          </h3>

          <div className="max-w-[280px] mx-auto aspect-[9/16] bg-slate-950 rounded-2xl overflow-hidden border border-slate-850 shadow-2xl relative">
            {videoUrl ? (
              <video
                src={videoUrl}
                controls
                className="w-full h-full object-cover"
                poster={thUrl || undefined}
              />
            ) : (
              <div className="w-full h-full flex flex-col items-center justify-center text-slate-600 p-6 text-center gap-3">
                <Film className="w-12 h-12 stroke-1" />
                <div>
                  <p className="font-medium text-sm text-slate-400">Video not compiled</p>
                  <p className="text-xs text-slate-500 mt-1">
                    Complete all 6 stages of the pipeline to synthesize and render the final MP4.
                  </p>
                </div>
              </div>
            )}
          </div>
        </div>

        {/* Download Links */}
        {videoUrl && (
          <div className="grid grid-cols-3 gap-3 mt-6">
            <a
              href={videoUrl}
              download="final_video.mp4"
              target="_blank"
              rel="noopener noreferrer"
              className="py-3 px-4 rounded-xl bg-emerald-600 hover:bg-emerald-700 text-white font-semibold text-xs flex items-center justify-center gap-1.5 transition-all duration-200"
            >
              <Download className="w-4 h-4" /> Video MP4
            </a>
            <a
              href={srtUrl}
              download="captions.srt"
              target="_blank"
              rel="noopener noreferrer"
              className="py-3 px-4 rounded-xl border border-slate-800 bg-slate-950/40 hover:bg-slate-800 text-slate-300 font-medium text-xs flex items-center justify-center gap-1.5 transition-all duration-200"
            >
              <FileText className="w-4 h-4" /> Captions SRT
            </a>
            <a
              href={thUrl}
              download="thumbnail.jpg"
              target="_blank"
              rel="noopener noreferrer"
              className="py-3 px-4 rounded-xl border border-slate-800 bg-slate-950/40 hover:bg-slate-800 text-slate-300 font-medium text-xs flex items-center justify-center gap-1.5 transition-all duration-200"
            >
              <ImageIcon className="w-4 h-4" /> Cover JPG
            </a>
          </div>
        )}
      </div>

      {/* Music Track slot */}
      <div className="bg-slate-900/60 border border-slate-800 rounded-2xl p-6 flex flex-col justify-between">
        <div>
          <h3 className="font-semibold text-lg text-slate-100 flex items-center gap-2 mb-2">
            <Music className="w-5 h-5 text-indigo-400" /> Background Music
          </h3>
          <p className="text-xs text-slate-400 mb-5 leading-normal">
            Upload an audio track. It will loop indefinitely and duck to <strong>-18dB</strong> automatically beneath the narration voiceover.
          </p>

          {/* Current Music state */}
          {project.music_url ? (
            <div className="p-4 rounded-xl bg-indigo-950/20 border border-indigo-900/40 flex items-center justify-between mb-6">
              <div className="flex items-center gap-2.5 min-w-0">
                <div className="p-2 rounded-lg bg-indigo-950 border border-indigo-900/40 text-indigo-400 shrink-0">
                  <Music className="w-4 h-4" />
                </div>
                <div className="min-w-0">
                  <p className="text-xs font-semibold text-slate-200 truncate">Audio soundtrack active</p>
                  <p className="text-[10px] text-indigo-400 mt-0.5">Ducked -18dB</p>
                </div>
              </div>
              <span className="text-[10px] font-semibold text-emerald-400 bg-emerald-950/60 border border-emerald-900/40 px-2.5 py-0.5 rounded-full flex items-center gap-1 shrink-0">
                <Check className="w-3.5 h-3.5" /> Ready
              </span>
            </div>
          ) : (
            <div className="p-4 rounded-xl bg-slate-950/40 border border-slate-850 text-slate-500 text-xs text-center mb-6">
              No custom background soundtrack active
            </div>
          )}

          {/* Drag & Drop uploader */}
          <div
            onDragEnter={handleDrag}
            onDragOver={handleDrag}
            onDragLeave={handleDrag}
            onDrop={handleDrop}
            className={`border-2 border-dashed rounded-2xl p-6 flex flex-col items-center justify-center gap-2 transition-all duration-200 relative ${
              dragActive
                ? 'border-indigo-500 bg-indigo-950/15'
                : 'border-slate-800 bg-slate-950/20 hover:border-slate-700/60'
            }`}
          >
            {uploading ? (
              <div className="flex flex-col items-center gap-2 py-4">
                <RefreshCw className="w-8 h-8 text-indigo-400 animate-spin" />
                <span className="text-xs text-slate-400">Uploading track...</span>
              </div>
            ) : (
              <>
                <Upload className="w-8 h-8 text-slate-500 stroke-1" />
                <div className="text-center">
                  <p className="text-xs text-slate-300 font-semibold">
                    Drag & Drop your audio file here
                  </p>
                  <p className="text-[10px] text-slate-500 mt-0.5">
                    Supports MP3, WAV, M4A, AAC
                  </p>
                </div>
                <label className="mt-2 py-1.5 px-4 bg-slate-800 hover:bg-slate-700 text-slate-200 text-xs font-semibold rounded-lg cursor-pointer transition-all duration-150">
                  Browse Files
                  <input
                    type="file"
                    accept="audio/*"
                    onChange={handleFileChange}
                    className="hidden"
                  />
                </label>
              </>
            )}
          </div>
        </div>

        {project.music_url && (
          <p className="text-[10px] text-slate-500 mt-4 leading-normal">
            Note: Uploading a new track clears the current compiled video. You must re-run the assembly stage to mix the new music.
          </p>
        )}
      </div>
    </div>
  );
}
