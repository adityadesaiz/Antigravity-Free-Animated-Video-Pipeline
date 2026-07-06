import React, { useState, useEffect } from 'react';
import { Video, Film, Plus, RefreshCw, Layers, Sparkles, FolderOpen, Play, CheckCircle } from 'lucide-react';

import QuotaMeter from './components/QuotaMeter';
import PipelineTimeline from './components/PipelineTimeline';
import VoiceSelector from './components/VoiceSelector';
import SceneEditor from './components/SceneEditor';
import FinalVideoPanel from './components/FinalVideoPanel';

const BACKEND_URL = 'http://localhost:8000';

export default function App() {
  const [projects, setProjects] = useState([]);
  const [selectedProjectId, setSelectedProjectId] = useState(null);
  const [quotas, setQuotas] = useState(null);
  const [loadingQuotas, setLoadingQuotas] = useState(false);
  const [loadingProjects, setLoadingProjects] = useState(false);

  // Project creation form state
  const [showCreateModal, setShowCreateModal] = useState(false);
  const [newName, setNewName] = useState('');
  const [newTopic, setNewTopic] = useState('');
  const [newLang, setNewLang] = useState('english');
  const [newVoice, setNewVoice] = useState('en-US-ChristopherNeural');
  const [newUseGeminiTts, setNewUseGeminiTts] = useState(false);
  const [newSceneCount, setNewSceneCount] = useState(5);
  const [creating, setCreating] = useState(false);

  const selectedProject = projects.find(p => p.id === selectedProjectId);

  // Load projects and quotas on startup
  useEffect(() => {
    fetchProjects();
    fetchQuotas();
    
    // Polling loop for active runs & live quotas
    const timer = setInterval(() => {
      fetchQuotas();
      // If selected project is currently running or queued, poll details to keep UI updated
      if (selectedProjectId) {
        const proj = projects.find(p => p.id === selectedProjectId);
        if (proj && (proj.status === 'running' || proj.status === 'queued')) {
          fetchProjectDetails(selectedProjectId);
        }
      }
    }, 4000);

    return () => clearInterval(timer);
  }, [selectedProjectId, projects]);

  const fetchQuotas = async () => {
    setLoadingQuotas(true);
    try {
      const resp = await fetch(`${BACKEND_URL}/api/quota`);
      if (resp.ok) {
        const data = await resp.json();
        setQuotas(data);
      }
    } catch (err) {
      console.error("Failed to fetch quotas:", err);
    } finally {
      setLoadingQuotas(false);
    }
  };

  const fetchProjects = async () => {
    setLoadingProjects(true);
    try {
      const resp = await fetch(`${BACKEND_URL}/api/projects`);
      if (resp.ok) {
        const data = await resp.json();
        setProjects(data);
        if (data.length > 0 && !selectedProjectId) {
          setSelectedProjectId(data[0].id);
        }
      }
    } catch (err) {
      console.error("Failed to fetch projects:", err);
    } finally {
      setLoadingProjects(false);
    }
  };

  const fetchProjectDetails = async (id) => {
    try {
      const resp = await fetch(`${BACKEND_URL}/api/projects/${id}`);
      if (resp.ok) {
        const data = await resp.json();
        setProjects(prev => prev.map(p => p.id === id ? data : p));
      }
    } catch (err) {
      console.error("Failed to fetch project details:", err);
    }
  };

  const handleCreateProject = async (e) => {
    e.preventDefault();
    if (!newName || !newTopic) return;

    setCreating(true);
    try {
      const resp = await fetch(`${BACKEND_URL}/api/projects`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({
          name: newName,
          topic: newTopic,
          language: newLang,
          voice: newVoice,
          use_gemini_tts: newUseGeminiTts,
          scene_count: newSceneCount
        })
      });
      if (resp.ok) {
        const newProj = await resp.json();
        setProjects(prev => [newProj, ...prev]);
        setSelectedProjectId(newProj.id);
        setShowCreateModal(false);
        // Reset form
        setNewName('');
        setNewTopic('');
        setNewLang('english');
        setNewVoice('en-US-ChristopherNeural');
        setNewUseGeminiTts(false);
        setNewSceneCount(5);
      }
    } catch (err) {
      alert("Failed to create project: " + err.message);
    } finally {
      setCreating(false);
    }
  };

  const handleRunPipeline = async () => {
    if (!selectedProjectId) return;
    try {
      const resp = await fetch(`${BACKEND_URL}/api/projects/${selectedProjectId}/run`, {
        method: 'POST'
      });
      if (resp.ok) {
        const data = await resp.json();
        // Update project state in-place
        setProjects(prev => prev.map(p => p.id === selectedProjectId ? data.project : p));
      }
    } catch (err) {
      alert("Failed to queue pipeline run: " + err.message);
    }
  };

  const handleUpdateVoiceConfig = async (lang, vc, useGemini) => {
    if (!selectedProjectId) return;
    try {
      const resp = await fetch(`${BACKEND_URL}/api/projects/${selectedProjectId}`, {
        method: 'PUT',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({
          language: lang,
          voice: vc,
          use_gemini_tts: useGemini
        })
      });
      if (resp.ok) {
        const data = await resp.json();
        setProjects(prev => prev.map(p => p.id === selectedProjectId ? data : p));
      }
    } catch (err) {
      console.error(err);
    }
  };

  const handleUpdateSceneText = async (sceneIdx, text) => {
    // Write local text edits
    const activeState = { ...selectedProject };
    activeState.scenes[sceneIdx].narration = text;
    // We make an HTTP PUT to update project name/topic details on backend
    // Since scenes aren't updated via standard PUT endpoint directly, we can update local and do a project PUT
    try {
      const resp = await fetch(`${BACKEND_URL}/api/projects/${selectedProjectId}`, {
        method: 'PUT',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify(activeState)
      });
      if (resp.ok) {
        const data = await resp.json();
        setProjects(prev => prev.map(p => p.id === selectedProjectId ? data : p));
      }
    } catch (err) {
      console.error(err);
    }
  };

  const handleRegenerateImage = async (sceneIdx) => {
    try {
      const resp = await fetch(`${BACKEND_URL}/api/projects/${selectedProjectId}/scenes/${sceneIdx}/regenerate-image`, {
        method: 'POST'
      });
      if (resp.ok) {
        await fetchProjectDetails(selectedProjectId);
        await fetchQuotas();
      }
    } catch (err) {
      console.error(err);
    }
  };

  const handleRegenerateAudio = async (sceneIdx) => {
    try {
      const resp = await fetch(`${BACKEND_URL}/api/projects/${selectedProjectId}/scenes/${sceneIdx}/regenerate-audio`, {
        method: 'POST'
      });
      if (resp.ok) {
        await fetchProjectDetails(selectedProjectId);
        await fetchQuotas();
      }
    } catch (err) {
      console.error(err);
    }
  };

  const handleRegenerateMotion = async (sceneIdx) => {
    try {
      const resp = await fetch(`${BACKEND_URL}/api/projects/${selectedProjectId}/scenes/${sceneIdx}/regenerate-motion`, {
        method: 'POST'
      });
      if (resp.ok) {
        await fetchProjectDetails(selectedProjectId);
      }
    } catch (err) {
      console.error(err);
    }
  };

  const handleMusicUpload = async (file) => {
    const formData = new FormData();
    formData.append('file', file);
    const resp = await fetch(`${BACKEND_URL}/api/projects/${selectedProjectId}/upload-music`, {
      method: 'POST',
      body: formData
    });
    if (resp.ok) {
      const data = await resp.json();
      setProjects(prev => prev.map(p => p.id === selectedProjectId ? data : p));
    } else {
      const err = await resp.json();
      throw new Error(err.detail || 'Upload failed');
    }
  };

  const handleDeleteProject = async (id) => {
    if (!confirm('Are you sure you want to delete this project?')) return;
    try {
      const resp = await fetch(`${BACKEND_URL}/api/projects/${id}`, {
        method: 'DELETE'
      });
      if (resp.ok) {
        setProjects(prev => prev.filter(p => p.id !== id));
        if (selectedProjectId === id) {
          setSelectedProjectId(null);
        }
      }
    } catch (err) {
      console.error(err);
    }
  };

  return (
    <div className="min-h-screen bg-slate-950 text-slate-100 flex flex-col">
      {/* Top Header */}
      <header className="border-b border-slate-900 bg-slate-950/80 sticky top-0 z-40 backdrop-blur">
        <div className="max-w-7xl mx-auto px-6 py-4 flex items-center justify-between">
          <div className="flex items-center gap-3">
            <div className="p-2.5 bg-gradient-to-br from-indigo-500 to-violet-600 rounded-xl text-white shadow-lg shadow-indigo-500/10">
              <Video className="w-6 h-6" />
            </div>
            <div>
              <h1 className="font-bold text-xl tracking-tight bg-gradient-to-r from-indigo-200 via-slate-100 to-indigo-300 bg-clip-text text-transparent">
                Antigravity AI Video Pipeline
              </h1>
              <p className="text-[10px] text-slate-500 font-medium">Enterprise Narrative Generator Dashboard</p>
            </div>
          </div>
          
          <div className="flex items-center gap-4">
            <button
              onClick={() => setShowCreateModal(true)}
              className="py-2.5 px-4 rounded-xl bg-indigo-600 hover:bg-indigo-700 text-white font-semibold text-sm flex items-center gap-1.5 transition-all duration-200 shadow-md shadow-indigo-600/10"
            >
              <Plus className="w-4 h-4" /> Create Project
            </button>
          </div>
        </div>
      </header>

      {/* Main Content Area */}
      <main className="flex-1 max-w-7xl w-full mx-auto px-6 py-8 space-y-8">
        {/* Quota meter strip */}
        <QuotaMeter
          quotas={quotas}
          onRefresh={fetchQuotas}
          loading={loadingQuotas}
        />

        {/* Project Selector dropdown */}
        <div className="flex flex-col md:flex-row md:items-center justify-between gap-4 bg-slate-900/40 border border-slate-900 rounded-2xl p-5">
          <div className="flex items-center gap-3">
            <div className="p-2 bg-slate-900 border border-slate-800 rounded-lg text-slate-400">
              <FolderOpen className="w-4 h-4" />
            </div>
            <div>
              <label className="block text-[10px] font-semibold text-slate-500 uppercase tracking-wider mb-1">
                Active Project
              </label>
              <div className="flex items-center gap-2">
                <select
                  value={selectedProjectId || ''}
                  onChange={(e) => setSelectedProjectId(e.target.value)}
                  className="bg-slate-950 border border-slate-800 rounded-lg px-3 py-1.5 text-sm font-semibold text-slate-200 focus:outline-none"
                >
                  <option value="" disabled>Select a project...</option>
                  {projects.map(p => (
                    <option key={p.id} value={p.id}>{p.name}</option>
                  ))}
                </select>
                
                {selectedProjectId && (
                  <button
                    onClick={() => handleDeleteProject(selectedProjectId)}
                    className="text-xs text-rose-400 hover:text-rose-300 ml-2"
                  >
                    Delete
                  </button>
                )}
              </div>
            </div>
          </div>

          {selectedProject && (
            <div className="flex items-center gap-3">
              <div className="text-right">
                <span className="text-[10px] text-slate-400 font-semibold block uppercase">Topic</span>
                <span className="text-sm font-medium text-slate-200 block truncate max-w-[300px]" title={selectedProject.topic}>
                  "{selectedProject.topic}"
                </span>
              </div>

              <button
                onClick={handleRunPipeline}
                disabled={selectedProject.status === 'running' || selectedProject.status === 'queued'}
                className="py-3 px-6 rounded-xl bg-gradient-to-r from-indigo-500 to-violet-600 hover:from-indigo-600 hover:to-violet-700 text-white font-bold text-sm shadow-lg shadow-indigo-500/10 transition-all duration-200 disabled:opacity-40 flex items-center gap-2"
              >
                <Play className="w-4 h-4 fill-current" />
                {selectedProject.status === 'paused' ? 'Resume Pipeline' : 'Run Full Pipeline'}
              </button>
            </div>
          )}
        </div>

        {/* Selected Project Dashboard details */}
        {selectedProject ? (
          <div className="space-y-8">
            {/* Timeline progression */}
            <PipelineTimeline
              stageStatus={selectedProject.stage_status}
              currentStage={selectedProject.current_stage}
              projectStatus={selectedProject.status}
              errorReason={selectedProject.error_reason}
              resumeTime={selectedProject.resume_time}
              metadata={selectedProject.metadata}
            />

            {/* Audio configuration & preview strip */}
            <div className="grid grid-cols-1 md:grid-cols-2 gap-6">
              <VoiceSelector
                language={selectedProject.language}
                setLanguage={(lang) => handleUpdateVoiceConfig(lang, selectedProject.voice, selectedProject.use_gemini_tts)}
                voice={selectedProject.voice}
                setVoice={(vc) => handleUpdateVoiceConfig(selectedProject.language, vc, selectedProject.use_gemini_tts)}
                useGeminiTts={selectedProject.use_gemini_tts}
                setUseGeminiTts={(useGemini) => handleUpdateVoiceConfig(selectedProject.language, selectedProject.voice, useGemini)}
                backendUrl={BACKEND_URL}
              />

              {/* Research Summary Card */}
              <div className="bg-slate-900/60 border border-slate-800 rounded-2xl p-6 flex flex-col justify-between">
                <div>
                  <h3 className="font-semibold text-lg text-slate-100 flex items-center gap-2 mb-4">
                    <Layers className="w-5 h-5 text-indigo-400" /> Grounded Research Summary
                  </h3>
                  {selectedProject.research_data ? (
                    <div className="space-y-4 max-h-[190px] overflow-y-auto pr-2">
                      <div>
                        <span className="text-[10px] font-bold text-slate-500 uppercase tracking-wider block mb-1">Key Facts</span>
                        <ul className="list-disc list-inside text-xs text-slate-300 space-y-1">
                          {selectedProject.research_data.facts?.slice(0, 4).map((f, i) => (
                            <li key={i} className="truncate" title={f}>{f}</li>
                          ))}
                        </ul>
                      </div>
                      <div>
                        <span className="text-[10px] font-bold text-slate-500 uppercase tracking-wider block mb-1">Timeline events</span>
                        <ul className="list-disc list-inside text-xs text-slate-300 space-y-1">
                          {selectedProject.research_data.timeline?.slice(0, 3).map((t, i) => (
                            <li key={i} className="truncate" title={t}>{t}</li>
                          ))}
                        </ul>
                      </div>
                    </div>
                  ) : (
                    <div className="text-center text-slate-500 text-xs py-8">
                      No research facts generated yet.
                    </div>
                  )}
                </div>
                <div className="text-[10px] text-slate-500 pt-3 border-t border-slate-850 mt-4">
                  Fact verification grounded using Google Search fallback routing.
                </div>
              </div>
            </div>

            {/* Split Screen scene storyboard editing */}
            <SceneEditor
              project={selectedProject}
              backendUrl={BACKEND_URL}
              onRegenerateImage={handleRegenerateImage}
              onRegenerateAudio={handleRegenerateAudio}
              onRegenerateMotion={handleRegenerateMotion}
              onUpdateSceneText={handleUpdateSceneText}
              imagenPoolRemaining={quotas?.imagen_pool?.remaining || 0}
            />

            {/* Compiled outputs & Music mixer */}
            <FinalVideoPanel
              project={selectedProject}
              backendUrl={BACKEND_URL}
              onMusicUpload={handleMusicUpload}
            />
          </div>
        ) : (
          <div className="bg-slate-900/30 border border-slate-900 rounded-3xl p-16 text-center text-slate-400 max-w-xl mx-auto mt-12">
            <Film className="w-12 h-12 mx-auto stroke-1 text-slate-600 mb-4 animate-pulse" />
            <h3 className="font-semibold text-lg text-slate-200">No Project Loaded</h3>
            <p className="text-sm text-slate-500 mt-2 leading-relaxed">
              Create a new project using the button in the top right to start a video narration generation pipeline.
            </p>
          </div>
        )}
      </main>

      {/* Footer */}
      <footer className="border-t border-slate-900 bg-slate-950 py-6 mt-12 text-center text-xs text-slate-600 font-medium">
        Antigravity Autonomous Studio © 2026. Made with Google DeepMind Advanced Agentic SDK.
      </footer>

      {/* Creation Modal */}
      {showCreateModal && (
        <div className="fixed inset-0 z-50 bg-slate-950/80 backdrop-blur-sm flex items-center justify-center p-4">
          <div className="bg-slate-900 border border-slate-800 rounded-2xl w-full max-w-lg p-6 shadow-2xl space-y-6">
            <div className="flex items-center justify-between pb-4 border-b border-slate-800">
              <h3 className="font-bold text-lg text-slate-100 flex items-center gap-1.5">
                <Sparkles className="w-5 h-5 text-indigo-400" /> Create Generation Project
              </h3>
              <button
                onClick={() => setShowCreateModal(false)}
                className="text-slate-500 hover:text-slate-300 font-semibold"
              >
                ✕
              </button>
            </div>

            <form onSubmit={handleCreateProject} className="space-y-4">
              <div>
                <label className="block text-xs font-semibold text-slate-400 uppercase tracking-wider mb-1">
                  Project Title
                </label>
                <input
                  type="text"
                  required
                  placeholder="E.g., Chandrayaan History"
                  value={newName}
                  onChange={(e) => setNewName(e.target.value)}
                  className="w-full bg-slate-950 border border-slate-800 rounded-xl px-4 py-3 text-sm text-slate-200 focus:outline-none focus:border-indigo-500/50"
                />
              </div>

              <div>
                <label className="block text-xs font-semibold text-slate-400 uppercase tracking-wider mb-1">
                  Topic Prompt
                </label>
                <textarea
                  required
                  rows={3}
                  placeholder="Describe what the video is about (e.g. 'How Aryabhata calculated Earth's circumference accurately 1500 years ago.')"
                  value={newTopic}
                  onChange={(e) => setNewTopic(e.target.value)}
                  className="w-full bg-slate-950 border border-slate-800 rounded-xl px-4 py-3 text-sm text-slate-200 focus:outline-none focus:border-indigo-500/50 resize-none"
                />
              </div>

              <div className="grid grid-cols-2 gap-4">
                <div>
                  <label className="block text-xs font-semibold text-slate-400 uppercase tracking-wider mb-1">
                    Language
                  </label>
                  <select
                    value={newLang}
                    onChange={(e) => setNewLang(e.target.value)}
                    className="w-full bg-slate-950 border border-slate-800 rounded-xl px-4 py-3 text-sm text-slate-200 focus:outline-none"
                  >
                    <option value="english">English</option>
                    <option value="hindi">Hindi (हिंदी)</option>
                  </select>
                </div>
                <div>
                  <label className="block text-xs font-semibold text-slate-400 uppercase tracking-wider mb-1">
                    Scene Count
                  </label>
                  <select
                    value={newSceneCount}
                    onChange={(e) => setNewSceneCount(parseInt(e.target.value))}
                    className="w-full bg-slate-950 border border-slate-800 rounded-xl px-4 py-3 text-sm text-slate-200 focus:outline-none"
                  >
                    <option value={3}>3 Scenes (Quick)</option>
                    <option value={5}>5 Scenes (Medium)</option>
                    <option value={8}>8 Scenes (Short Form)</option>
                    <option value={10}>10 Scenes (Standard)</option>
                  </select>
                </div>
              </div>

              <div className="flex justify-end gap-3 pt-4 border-t border-slate-800">
                <button
                  type="button"
                  onClick={() => setShowCreateModal(false)}
                  className="py-2.5 px-5 rounded-xl border border-slate-800 hover:bg-slate-800 text-slate-300 text-sm font-semibold transition-all"
                >
                  Cancel
                </button>
                <button
                  type="submit"
                  disabled={creating}
                  className="py-2.5 px-5 rounded-xl bg-indigo-600 hover:bg-indigo-700 text-white text-sm font-semibold transition-all disabled:opacity-50"
                >
                  {creating ? 'Creating...' : 'Create & Load'}
                </button>
              </div>
            </form>
          </div>
        </div>
      )}
    </div>
  );
}
