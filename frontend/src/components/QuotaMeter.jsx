import React from 'react';
import { BarChart3, Zap, RefreshCw, AlertTriangle } from 'lucide-react';

export default function QuotaMeter({ quotas, onRefresh, loading }) {
  if (!quotas) {
    return (
      <div className="bg-slate-900/60 backdrop-blur border border-slate-800 rounded-xl p-4 flex items-center justify-center h-28">
        <span className="text-sm text-slate-400">Loading quota statistics...</span>
      </div>
    );
  }

  const formatResetTime = (isoStr) => {
    if (!isoStr) return '';
    try {
      const date = new Date(isoStr);
      return date.toLocaleTimeString([], { hour: '2-digit', minute: '2-digit' });
    } catch {
      return '';
    }
  };

  const getUsageColor = (used, limit) => {
    const pct = (used / limit) * 100;
    if (pct >= 100) return 'bg-rose-500';
    if (pct >= 80) return 'bg-amber-500';
    return 'bg-emerald-500';
  };

  // Extract key model categories
  const models = Object.entries(quotas).filter(([key]) => key !== 'imagen_pool' && key !== 'earliest_reset');
  const imagenPool = quotas.imagen_pool;

  return (
    <div className="bg-slate-900/80 backdrop-blur border border-slate-800 rounded-2xl p-6 shadow-xl relative overflow-hidden">
      {/* Title & Controls */}
      <div className="flex items-center justify-between mb-6">
        <div className="flex items-center gap-2">
          <BarChart3 className="w-5 h-5 text-indigo-400" />
          <h2 className="font-semibold text-lg text-slate-100">Live API Quota Tracker</h2>
        </div>
        <div className="flex items-center gap-3">
          {quotas.earliest_reset && (
            <span className="text-xs text-slate-400 bg-slate-800/80 px-3 py-1.5 rounded-lg border border-slate-700">
              Resets at: <strong className="text-indigo-300">{formatResetTime(quotas.earliest_reset)}</strong> (Pacific)
            </span>
          )}
          <button
            onClick={onRefresh}
            disabled={loading}
            className="p-1.5 text-slate-400 hover:text-indigo-400 hover:bg-slate-800 rounded-lg transition-all duration-200 disabled:opacity-50"
            title="Refresh Quotas"
          >
            <RefreshCw className={`w-4 h-4 ${loading ? 'animate-spin' : ''}`} />
          </button>
        </div>
      </div>

      {/* Main Grid */}
      <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-4 gap-6">
        {/* Imagen Pool Summary Card */}
        {imagenPool && (
          <div className="md:col-span-2 lg:col-span-1 bg-gradient-to-br from-indigo-950/40 to-slate-900 border border-indigo-900/40 rounded-xl p-5 relative overflow-hidden group">
            <div className="absolute top-0 right-0 w-24 h-24 bg-indigo-500/10 rounded-full blur-2xl transform translate-x-4 -translate-y-4"></div>
            <div className="flex justify-between items-start mb-3">
              <div>
                <span className="text-xs font-semibold uppercase tracking-wider text-indigo-400">Image Gen Pool</span>
                <h3 className="text-2xl font-bold text-slate-100 mt-1">
                  {imagenPool.remaining} <span className="text-sm font-normal text-slate-400">/ {imagenPool.limit} remaining</span>
                </h3>
              </div>
              <Zap className={`w-5 h-5 ${imagenPool.remaining === 0 ? 'text-rose-400' : 'text-indigo-400'}`} />
            </div>

            {/* Progress Bar */}
            <div className="w-full bg-slate-800 rounded-full h-2.5 mb-3 overflow-hidden">
              <div
                className={`h-full transition-all duration-500 ${imagenPool.remaining === 0 ? 'bg-rose-500' : 'bg-indigo-500'}`}
                style={{ width: `${(imagenPool.remaining / imagenPool.limit) * 100}%` }}
              ></div>
            </div>

            {imagenPool.remaining === 0 ? (
              <span className="flex items-center gap-1 text-[11px] text-rose-400">
                <AlertTriangle className="w-3.5 h-3.5" /> Overflow routing to Pollinations.ai active
              </span>
            ) : (
              <span className="text-[11px] text-slate-400">
                Free Gemini image generation, overflowing to Pollinations.ai.
              </span>
            )}
          </div>
        )}

        {/* Text and TTS Models usage lists */}
        {models.map(([name, limitData]) => {
          const used = limitData.used_rpd;
          const limit = limitData.rpd_limit;
          const pct = Math.min(100, (used / limit) * 100);

          return (
            <div
              key={name}
              className="bg-slate-900/40 border border-slate-800/80 rounded-xl p-4 hover:border-slate-700/60 transition-all duration-300 flex flex-col justify-between"
            >
              <div className="flex justify-between items-start mb-2">
                <div className="max-w-[70%]">
                  <h4 className="text-sm font-medium text-slate-200 truncate" title={name}>
                    {name}
                  </h4>
                  <span className="text-[10px] text-slate-500 font-mono">
                    Limit: {limitData.rpm_limit} RPM
                  </span>
                </div>
                <span className={`text-xs px-2 py-0.5 rounded-full font-mono font-semibold ${
                  limitData.is_exhausted 
                    ? 'bg-rose-500/10 text-rose-400 border border-rose-500/20' 
                    : 'bg-indigo-500/10 text-indigo-300 border border-indigo-500/10'
                }`}>
                  {used}/{limit} RPD
                </span>
              </div>

              <div>
                <div className="w-full bg-slate-800 rounded-full h-1.5 mb-1.5 overflow-hidden">
                  <div
                    className={`h-full transition-all duration-500 ${getUsageColor(used, limit)}`}
                    style={{ width: `${pct}%` }}
                  ></div>
                </div>
                {limitData.is_exhausted && (
                  <span className="text-[10px] text-rose-400 font-medium flex items-center gap-0.5">
                    Circuit broken — fallback active
                  </span>
                )}
              </div>
            </div>
          );
        })}
      </div>
    </div>
  );
}
