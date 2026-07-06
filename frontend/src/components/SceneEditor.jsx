import React, { useState } from 'react';
import { Play, Pause, Image as ImageIcon, Volume2, Film, RefreshCw, AlertCircle, Check } from 'lucide-react';

export default function SceneEditor({
  project,
  backendUrl,
  onRegenerateImage,
  onRegenerateAudio,
  onRegenerateMotion,
  onUpdateSceneText,
  imagenPoolRemaining
}) {
  const [selectedIdx, setSelectedIdx] = useState(0);
  const [audioPlaying, setAudioPlaying] = useState({});
  const [editTexts, setEditTexts] = useState({});
  const [saving, setSaving] = useState({});

  const scenes = project.scenes || [];
  const activeScene = scenes[selectedIdx];

  if (scenes.length === 0) {
    return (
      <div className="bg-slate-900/60 backdrop-blur border border-slate-800 rounded-2xl p-8 text-center text-slate-400">
        <ImageIcon className="w-10 h-10 mx-auto text-slate-600 mb-3" />
        <p className="font-medium text-sm">No scenes available yet.</p>
        <p className="text-xs text-slate-500 mt-1">
          Complete the Scripting stage of your project to generate the storyboard.
        </p>
      </div>
    );
  }

  const handlePlayAudio = (idx, url) => {
    if (audioPlaying[idx]) {
      audioPlaying[idx].pause();
      setAudioPlaying({ ...audioPlaying, [idx]: null });
      return;
    }
    const fullUrl = `${backendUrl}${url}`;
    const audio = new Audio(fullUrl);
    audio.play();
    audio.onended = () => {
      setAudioPlaying({ ...audioPlaying, [idx]: null });
    };
    setAudioPlaying({ ...audioPlaying, [idx]: audio });
  };

  const handleSaveText = async (idx) => {
    const text = editTexts[idx] !== undefined ? editTexts[idx] : scenes[idx].narration;
    setSaving({ ...saving, [idx]: true });
    try {
      await onUpdateSceneText(idx, text);
    } catch (err) {
      alert("Failed to update narration text.");
    } finally {
      setSaving({ ...saving, [idx]: false });
    }
  };

  return (
    <div className="space-y-6">
      {/* Horizontal Storyboard Navigation */}
      <div className="flex gap-3 overflow-x-auto pb-3 scrollbar-thin">
        {scenes.map((scene, idx) => {
          const isSelected = selectedIdx === idx;
          const imgUrl = scene.image_url ? `${backendUrl}${scene.image_url}` : null;
          return (
            <button
              key={idx}
              onClick={() => setSelectedIdx(idx)}
              className={`flex-shrink-0 w-28 text-left rounded-xl border p-2 transition-all duration-200 ${
                isSelected
                  ? 'border-violet-500 bg-violet-950/20 ring-1 ring-violet-500/30'
                  : 'border-slate-800 bg-slate-900/40 hover:border-slate-700/60'
              }`}
            >
              <div className="aspect-[9/16] w-full bg-slate-950 rounded-lg overflow-hidden relative mb-2">
                {imgUrl ? (
                  <img src={imgUrl} alt={`Scene ${idx}`} className="w-full h-full object-cover" />
                ) : (
                  <div className="w-full h-full flex items-center justify-center text-slate-700">
                    <ImageIcon className="w-5 h-5" />
                  </div>
                )}
                <span className="absolute bottom-1 right-1 bg-slate-950/80 text-[9px] text-slate-300 px-1.5 py-0.5 rounded font-mono">
                  #{idx + 1}
                </span>
              </div>
              <p className="text-[10px] text-slate-300 font-medium truncate">
                {scene.narration || 'No script'}
              </p>
            </button>
          );
        })}
      </div>

      {/* Split Screen Editor */}
      <div className="grid grid-cols-1 lg:grid-cols-2 gap-6">
        {/* Left Panel: Visuals & Motion Preview */}
        <div className="bg-slate-900/60 border border-slate-800 rounded-2xl p-6 flex flex-col justify-between">
          <div>
            <div className="flex items-center justify-between mb-4">
              <h4 className="font-semibold text-sm text-slate-200 flex items-center gap-1.5">
                <Film className="w-4 h-4 text-violet-400" /> Visual Preview (Scene #{selectedIdx + 1})
              </h4>
              {activeScene.image_provider && (
                <span className="text-[10px] font-mono bg-slate-800 text-slate-400 px-2 py-0.5 rounded border border-slate-700">
                  Model: {activeScene.image_provider}
                </span>
              )}
            </div>

            {/* Main Visual Frame (Portrait 9:16 Aspect Ratio) */}
            <div className="max-w-[260px] mx-auto aspect-[9/16] bg-slate-950 rounded-2xl overflow-hidden border border-slate-800 relative group shadow-2xl">
              {activeScene.video_url ? (
                <video
                  src={`${backendUrl}${activeScene.video_url}`}
                  controls
                  loop
                  muted
                  className="w-full h-full object-cover"
                />
              ) : activeScene.image_url ? (
                <img
                  src={`${backendUrl}${activeScene.image_url}`}
                  alt="Scene Visual"
                  className="w-full h-full object-cover"
                />
              ) : (
                <div className="w-full h-full flex flex-col items-center justify-center text-slate-600 gap-2">
                  <ImageIcon className="w-10 h-10 stroke-1" />
                  <span className="text-xs">No visual generated</span>
                </div>
              )}
            </div>
          </div>

          {/* Action Row */}
          <div className="grid grid-cols-2 gap-3 mt-6">
            <button
              onClick={() => onRegenerateImage(selectedIdx)}
              className="py-3 px-4 rounded-xl border border-slate-800 bg-slate-950/40 hover:bg-slate-800 text-slate-300 font-medium text-xs flex items-center justify-center gap-2 transition-all duration-200"
              title="Regenerate scene image with Imagen 4/Pollinations"
            >
              <RefreshCw className="w-3.5 h-3.5" />
              <span>Regenerate Image</span>
            </button>
            <button
              onClick={() => onRegenerateMotion(selectedIdx)}
              disabled={!activeScene.image_url}
              className="py-3 px-4 rounded-xl border border-slate-800 bg-slate-950/40 hover:bg-slate-800 text-slate-300 font-medium text-xs flex items-center justify-center gap-2 transition-all duration-200 disabled:opacity-40"
              title="Regenerate FFmpeg Ken Burns zoompan clip"
            >
              <Film className="w-3.5 h-3.5" />
              <span>Regenerate Motion</span>
            </button>
          </div>
          <p className="text-[10px] text-slate-500 mt-2 text-center">
            Regenerating resets downstream stages (Assembly) requiring you to re-build the final video.
          </p>
        </div>

        {/* Right Panel: Narration & TTS script */}
        <div className="bg-slate-900/60 border border-slate-800 rounded-2xl p-6 flex flex-col justify-between">
          <div>
            <div className="flex items-center justify-between mb-4">
              <h4 className="font-semibold text-sm text-slate-200 flex items-center gap-1.5">
                <Volume2 className="w-4 h-4 text-violet-400" /> Narration & Subtitle Script
              </h4>
              {activeScene.audio_duration && (
                <span className="text-[10px] bg-slate-800 text-slate-300 px-2 py-0.5 rounded font-mono">
                  Duration: {activeScene.audio_duration.toFixed(2)}s
                </span>
              )}
            </div>

            {/* Narration Script Textarea */}
            <div className="space-y-4">
              <div>
                <label className="block text-[10px] font-semibold text-slate-500 uppercase mb-1">
                  Spoken Script Text (Devanagari if Hindi)
                </label>
                <textarea
                  value={editTexts[selectedIdx] !== undefined ? editTexts[selectedIdx] : activeScene.narration}
                  onChange={(e) => setEditTexts({ ...editTexts, [selectedIdx]: e.target.value })}
                  rows={4}
                  className="w-full bg-slate-950 border border-slate-800 rounded-xl px-4 py-3 text-sm text-slate-200 focus:outline-none focus:border-violet-500/50 resize-none font-medium leading-relaxed"
                />
              </div>

              {/* Character/Word count alert */}
              <div className="flex justify-between items-center text-[10px] text-slate-500">
                <span>Max recommended: 25 words</span>
                <span className={`${
                  (editTexts[selectedIdx] || activeScene.narration || '').split(/\s+/).length > 25 
                    ? 'text-amber-400 font-semibold' 
                    : ''
                }`}>
                  {(editTexts[selectedIdx] || activeScene.narration || '').split(/\s+/).filter(Boolean).length} words
                </span>
              </div>

              {/* Optional Prompt viewer */}
              <div>
                <label className="block text-[10px] font-semibold text-slate-500 uppercase mb-1">
                  AI Image Prompt used
                </label>
                <div className="bg-slate-950 border border-slate-850 p-3 rounded-lg text-xs text-slate-400 leading-normal select-all">
                  {activeScene.image_prompt}
                </div>
              </div>
            </div>
          </div>

          {/* Action Row */}
          <div className="space-y-3 mt-6">
            <div className="grid grid-cols-2 gap-3">
              <button
                onClick={() => handleSaveText(selectedIdx)}
                disabled={saving[selectedIdx]}
                className="py-3 px-4 rounded-xl bg-violet-600 hover:bg-violet-700 text-white font-semibold text-xs flex items-center justify-center gap-1.5 transition-all duration-200 disabled:opacity-50"
              >
                {saving[selectedIdx] ? (
                  <RefreshCw className="w-3.5 h-3.5 animate-spin" />
                ) : (
                  <Check className="w-3.5 h-3.5" />
                )}
                <span>Save Script text</span>
              </button>
              
              <button
                onClick={() => onRegenerateAudio(selectedIdx)}
                disabled={!activeScene.narration}
                className="py-3 px-4 rounded-xl border border-slate-800 bg-slate-950/40 hover:bg-slate-800 text-slate-300 font-medium text-xs flex items-center justify-center gap-2 transition-all duration-200"
                title="Synthesize narration again from active script text"
              >
                <Volume2 className="w-3.5 h-3.5" />
                <span>Re-voice Scene</span>
              </button>
            </div>

            {/* Play Audio segment preview */}
            {activeScene.audio_url && (
              <button
                onClick={() => handlePlayAudio(selectedIdx, activeScene.audio_url)}
                className={`w-full py-2.5 rounded-lg border font-medium text-[11px] flex items-center justify-center gap-1.5 transition-all duration-150 ${
                  audioPlaying[selectedIdx]
                    ? 'border-rose-500/30 bg-rose-950/15 text-rose-300'
                    : 'border-slate-800 bg-slate-950/40 text-slate-400 hover:text-slate-300'
                }`}
              >
                {audioPlaying[selectedIdx] ? (
                  <>
                    <Pause className="w-3.5 h-3.5 fill-current" /> Stop Narration
                  </>
                ) : (
                  <>
                    <Play className="w-3.5 h-3.5 fill-current" /> Play Voiceover
                  </>
                )}
              </button>
            )}
          </div>
        </div>
      </div>
    </div>
  );
}
