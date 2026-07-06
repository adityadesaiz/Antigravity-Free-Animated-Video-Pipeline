import React from 'react';
import { CheckCircle2, Circle, AlertCircle, RefreshCcw, HelpCircle, Loader2 } from 'lucide-react';

const STAGE_LABELS = {
  research: { name: 'Research', desc: 'Facts Grounding' },
  script: { name: 'Scripting', desc: 'Narration & Prompts' },
  images: { name: 'Images', desc: 'Visual Generation' },
  motion: { name: 'Motion', desc: 'Ken Burns Pan/Zoom' },
  audio: { name: 'Audio', desc: 'Neural TTS' },
  assembly: { name: 'Assembly', desc: 'Stitching & Ducking' }
};

export default function PipelineTimeline({ stageStatus, currentStage, projectStatus, errorReason, resumeTime, metadata }) {
  const stages = ['research', 'script', 'images', 'audio', 'motion', 'assembly'];

  const getStageStatus = (stage) => {
    return stageStatus[stage] || 'idle';
  };

  const getStageIcon = (status, isCurrent) => {
    switch (status) {
      case 'completed':
        return <CheckCircle2 className="w-6 h-6 text-emerald-400 fill-emerald-950/20" />;
      case 'failed':
        return <AlertCircle className="w-6 h-6 text-rose-500 fill-rose-950/20" />;
      case 'running':
        return <Loader2 className="w-6 h-6 text-indigo-400 animate-spin" />;
      default:
        return isCurrent && projectStatus === 'running' ? (
          <Loader2 className="w-6 h-6 text-indigo-400 animate-spin" />
        ) : (
          <Circle className="w-6 h-6 text-slate-600" />
        );
    }
  };

  const getStageStyle = (status, isCurrent) => {
    if (status === 'completed') return 'border-emerald-500/30 bg-emerald-950/10 text-slate-100';
    if (status === 'failed') return 'border-rose-500/30 bg-rose-950/10 text-slate-100';
    if (status === 'running' || (isCurrent && projectStatus === 'running')) {
      return 'border-indigo-500/50 bg-indigo-950/20 text-slate-100 ring-2 ring-indigo-500/20';
    }
    return 'border-slate-800 bg-slate-900/40 text-slate-400';
  };

  const getModelUsed = (stage) => {
    if (!metadata) return null;
    if (stage === 'research') return metadata.research_model;
    if (stage === 'script') return metadata.script_model;
    return null;
  };

  return (
    <div className="bg-slate-900/60 backdrop-blur border border-slate-800 rounded-2xl p-6 shadow-xl">
      <div className="flex justify-between items-center mb-6">
        <div>
          <h3 className="font-semibold text-lg text-slate-100">Generation Pipeline Progress</h3>
          <p className="text-xs text-slate-400 mt-1">
            Status: <span className={`font-semibold capitalize ${
              projectStatus === 'completed' ? 'text-emerald-400' :
              projectStatus === 'running' ? 'text-indigo-400' :
              projectStatus === 'paused' ? 'text-amber-400' :
              projectStatus === 'failed' ? 'text-rose-400' : 'text-slate-400'
            }`}>{projectStatus}</span>
          </p>
        </div>

        {/* Global errors or resume countdown alerts */}
        {projectStatus === 'paused' && (
          <div className="flex items-center gap-2 bg-amber-950/30 border border-amber-900/50 text-amber-300 text-xs px-4 py-2.5 rounded-xl max-w-md">
            <RefreshCcw className="w-4 h-4 animate-spin-slow shrink-0" />
            <div>
              <p className="font-medium">Quota paused (resumable)</p>
              <p className="text-[10px] text-amber-400 mt-0.5">
                Model RPD limits hit. Resumes: <span className="font-bold">{resumeTime ? new Date(resumeTime).toLocaleTimeString() : 'Midnight'}</span>. All completed stage work has been saved.
              </p>
            </div>
          </div>
        )}

        {projectStatus === 'failed' && errorReason && (
          <div className="flex items-center gap-2 bg-rose-950/20 border border-rose-900/40 text-rose-300 text-xs px-4 py-2.5 rounded-xl max-w-md">
            <AlertCircle className="w-4 h-4 shrink-0" />
            <div>
              <p className="font-medium">Execution failed</p>
              <p className="text-[10px] text-rose-400 mt-0.5 truncate max-w-[320px]">{errorReason}</p>
            </div>
          </div>
        )}
      </div>

      {/* Horizontal Steps Timeline */}
      <div className="relative flex flex-col md:flex-row gap-6 md:gap-3 items-stretch justify-between">
        {stages.map((stage, idx) => {
          const status = getStageStatus(stage);
          const isCurrent = currentStage === stage;
          const modelUsed = getModelUsed(stage);

          return (
            <div key={stage} className="flex-1 flex flex-col md:flex-row items-center md:items-start gap-4">
              {/* Card Container */}
              <div className={`w-full p-4 border rounded-xl flex items-start gap-3 transition-all duration-300 ${getStageStyle(status, isCurrent)}`}>
                <div className="mt-0.5 shrink-0">
                  {getStageIcon(status, isCurrent)}
                </div>
                <div className="flex-1 min-w-0">
                  <div className="flex items-center justify-between gap-1">
                    <span className="font-medium text-sm truncate">{STAGE_LABELS[stage].name}</span>
                    <span className="text-[9px] uppercase tracking-wider bg-slate-800 text-slate-300 px-1.5 py-0.5 rounded font-mono shrink-0">
                      Stage {idx + 1}
                    </span>
                  </div>
                  <p className="text-[11px] text-slate-400 mt-0.5 truncate">{STAGE_LABELS[stage].desc}</p>
                  
                  {/* Status Indicator labels */}
                  {status === 'running' && (
                    <span className="inline-block mt-2 text-[9px] px-1.5 py-0.5 rounded bg-indigo-500/10 text-indigo-400 font-medium">
                      Executing Stage...
                    </span>
                  )}
                  {status === 'completed' && (
                    <span className="inline-block mt-2 text-[9px] px-1.5 py-0.5 rounded bg-emerald-500/10 text-emerald-400 font-medium">
                      Finished
                    </span>
                  )}
                  {modelUsed && (
                    <div className="mt-2 text-[9px] text-indigo-300 bg-indigo-950/40 border border-indigo-900/30 px-1.5 py-0.5 rounded truncate font-mono" title={modelUsed}>
                      {modelUsed}
                    </div>
                  )}
                </div>
              </div>

              {/* Connecting Divider line (horizontal on md/lg, vertical on mobile is skipped) */}
              {idx < stages.length - 1 && (
                <div className="hidden md:block w-px h-1 bg-slate-800 mt-12 shrink-0"></div>
              )}
            </div>
          );
        })}
      </div>
    </div>
  );
}
