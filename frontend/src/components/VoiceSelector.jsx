import React, { useState, useEffect } from 'react';
import { Volume2, Play, Square, Sparkles } from 'lucide-react';

const VOICES = {
  English: [
    { id: 'en-US-ChristopherNeural', name: 'Christopher (US - Male)' },
    { id: 'en-IN-NeerjaNeural', name: 'Neerja (India - Female)' },
    { id: 'en-US-GuyNeural', name: 'Guy (US - Male)' },
    { id: 'en-US-JennyNeural', name: 'Jenny (US - Female)' }
  ],
  Hindi: [
    { id: 'hi-IN-MadhurNeural', name: 'Madhur (Hindi - Male)' },
    { id: 'hi-IN-SwaraNeural', name: 'Swara (Hindi - Female)' }
  ]
};

export default function VoiceSelector({
  language,
  setLanguage,
  voice,
  setVoice,
  useGeminiTts,
  setUseGeminiTts,
  backendUrl
}) {
  const [playing, setPlaying] = useState(false);
  const [audio, setAudio] = useState(null);

  // Sync default voice when language changes
  useEffect(() => {
    const list = VOICES[language === 'hindi' ? 'Hindi' : 'English'];
    if (!list.find(v => v.id === voice)) {
      setVoice(list[0].id);
    }
  }, [language]);

  const handlePreview = async () => {
    if (playing) {
      if (audio) {
        audio.pause();
        setPlaying(false);
      }
      return;
    }

    try {
      const previewText = language === 'hindi'
        ? "नमस्ते, यह आपके वीडियो के लिए आवाज़ का पूर्वावलोकन है।"
        : "Hello, this is a preview of the voice for your video.";
      
      const query = new URLSearchParams({
        voice: voice,
        text: previewText,
        use_gemini: useGeminiTts ? 'true' : 'false'
      }).toString();

      const url = `${backendUrl}/api/voice-preview?${query}`;
      
      const newAudio = new Audio(url);
      setAudio(newAudio);
      setPlaying(true);
      
      newAudio.play();
      newAudio.onended = () => {
        setPlaying(false);
      };
      newAudio.onerror = () => {
        setPlaying(false);
        alert("Failed to load voice preview.");
      };
    } catch (err) {
      console.error(err);
      setPlaying(false);
    }
  };

  return (
    <div className="bg-slate-900/60 backdrop-blur border border-slate-800 rounded-2xl p-6 shadow-xl">
      <div className="flex items-center gap-2 mb-5">
        <Volume2 className="w-5 h-5 text-violet-400" />
        <h3 className="font-semibold text-lg text-slate-100">Audio & Voice Configuration</h3>
      </div>

      <div className="space-y-6">
        {/* Language Select */}
        <div>
          <label className="block text-xs font-semibold text-slate-400 uppercase tracking-wider mb-2">
            Output Language
          </label>
          <div className="grid grid-cols-2 gap-3">
            <button
              onClick={() => setLanguage('english')}
              className={`py-3 px-4 rounded-xl border font-medium text-sm transition-all duration-200 ${
                language === 'english'
                  ? 'border-violet-500/50 bg-violet-950/20 text-violet-200'
                  : 'border-slate-800 bg-slate-950/40 text-slate-400 hover:border-slate-700/60'
              }`}
            >
              🇬🇧 English Script
            </button>
            <button
              onClick={() => setLanguage('hindi')}
              className={`py-3 px-4 rounded-xl border font-medium text-sm transition-all duration-200 ${
                language === 'hindi'
                  ? 'border-violet-500/50 bg-violet-950/20 text-violet-200'
                  : 'border-slate-800 bg-slate-950/40 text-slate-400 hover:border-slate-700/60'
              }`}
            >
              🇮🇳 Hindi Script (हिंदी)
            </button>
          </div>
        </div>

        {/* Voice Selector Dropdown */}
        <div>
          <label className="block text-xs font-semibold text-slate-400 uppercase tracking-wider mb-2">
            Select Voice Actor
          </label>
          <div className="flex gap-3">
            <select
              value={voice}
              onChange={(e) => setVoice(e.target.value)}
              className="flex-1 bg-slate-950 border border-slate-800 rounded-xl px-4 py-3 text-sm text-slate-200 focus:outline-none focus:border-violet-500/50"
            >
              {(language === 'hindi' ? VOICES.Hindi : VOICES.English).map((v) => (
                <option key={v.id} value={v.id}>
                  {v.name}
                </option>
              ))}
            </select>

            {/* Listen Button */}
            <button
              onClick={handlePreview}
              className={`px-5 rounded-xl font-medium text-sm flex items-center gap-2 transition-all duration-200 ${
                playing
                  ? 'bg-rose-600 hover:bg-rose-700 text-white'
                  : 'bg-slate-800 hover:bg-slate-700 text-slate-200'
              }`}
            >
              {playing ? (
                <>
                  <Square className="w-4 h-4" /> Stop
                </>
              ) : (
                <>
                  <Play className="w-4 h-4 fill-current" /> Preview
                </>
              )}
            </button>
          </div>
        </div>

        {/* Gemini Premium TTS Toggle */}
        <div className="pt-4 border-t border-slate-800/80">
          <div className="flex items-start justify-between gap-4 p-4 rounded-xl bg-slate-950/55 border border-slate-800/60">
            <div className="flex gap-3">
              <div className="mt-0.5 p-1.5 rounded-lg bg-indigo-950/50 border border-indigo-900/40 text-indigo-400">
                <Sparkles className="w-4 h-4" />
              </div>
              <div>
                <h4 className="text-sm font-medium text-slate-200">Use Premium Gemini Voice</h4>
                <p className="text-xs text-slate-400 mt-1">
                  Enables expressive, human-like voice synthesis using Google's TTS models.
                </p>
                <span className="inline-block mt-2 text-[9px] font-mono text-indigo-400 bg-indigo-950/80 border border-indigo-900/50 px-2 py-0.5 rounded">
                  Requires GOOGLE_API_KEY · falls back to free edge-tts otherwise
                </span>
              </div>
            </div>
            <button
              onClick={() => setUseGeminiTts(!useGeminiTts)}
              className={`relative inline-flex h-6 w-11 shrink-0 cursor-pointer rounded-full border-2 border-transparent transition-colors duration-200 ease-in-out focus:outline-none ${
                useGeminiTts ? 'bg-indigo-600' : 'bg-slate-700'
              }`}
            >
              <span
                className={`pointer-events-none inline-block h-5 w-5 transform rounded-full bg-white shadow ring-0 transition duration-200 ease-in-out ${
                  useGeminiTts ? 'translate-x-5' : 'translate-x-0'
                }`}
              />
            </button>
          </div>
        </div>
      </div>
    </div>
  );
}
