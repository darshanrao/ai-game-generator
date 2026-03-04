'use client';

import { useEffect, useRef } from 'react';
import LoadingSpinner from './LoadingSpinner';

export interface ActivityItem {
  id: string;
  type: 'turn' | 'tool' | 'build_log' | 'message';
  toolName?: string;
  label: string;
  status: 'running' | 'done' | 'error';
  durationMs?: number;
  buildLines?: string[];
  turn: number;
}

interface ActivityFeedProps {
  items: ActivityItem[];
  currentTurn: number;
  maxTurns: number;
}

const TOOL_ICONS: Record<string, string> = {
  write_files: '✏️',
  write_file: '✏️',
  diff_edit: '✂️',
  read_file: '📖',
  list_files_recursive: '📁',
  search_files: '🔍',
  view_source_code_definitions_top_level: '🗂️',
  run_build: '🔨',
  run_playtest: '🎮',
  get_phaser_docs: '📚',
  generate_asset: '🎨',
  prepare_game_assets: '🎨',
};

function getIcon(toolName?: string): string {
  if (!toolName) return '⚙️';
  return TOOL_ICONS[toolName] ?? '⚙️';
}

function formatDuration(ms?: number): string {
  if (ms === undefined) return '';
  if (ms < 1000) return `${ms}ms`;
  return `${(ms / 1000).toFixed(1)}s`;
}

export default function ActivityFeed({ items, currentTurn, maxTurns }: ActivityFeedProps) {
  const bottomRef = useRef<HTMLDivElement>(null);

  useEffect(() => {
    bottomRef.current?.scrollIntoView({ behavior: 'smooth' });
  }, [items]);

  return (
    <div className="flex flex-col gap-1 w-full">
      {/* Header */}
      <div className="flex items-center justify-between px-3 py-2 rounded-lg bg-accent-primary/10 border border-accent-primary/20">
        <div className="flex items-center gap-2">
          <LoadingSpinner size={14} />
          <span className="text-sm font-medium text-text-primary">Building your game...</span>
        </div>
        {currentTurn > 0 && (
          <span className="text-xs text-text-muted">
            Turn {currentTurn} / {maxTurns}
          </span>
        )}
      </div>

      {/* Activity Items */}
      {items.length > 0 && (
        <div className="flex flex-col gap-0.5 max-h-[260px] overflow-y-auto">
          {items.map((item) => (
            <div key={item.id} className="flex flex-col">
              <div className="flex items-center gap-2 px-3 py-1.5 rounded-md hover:bg-bg-hover transition-colors">
                {/* Status icon */}
                <div className="w-4 flex-shrink-0 flex items-center justify-center">
                  {item.status === 'running' ? (
                    <LoadingSpinner size={12} />
                  ) : item.status === 'done' ? (
                    <span className="text-green-500 text-xs">✓</span>
                  ) : (
                    <span className="text-red-500 text-xs">✗</span>
                  )}
                </div>

                {/* Tool icon */}
                <span className="text-sm flex-shrink-0">{getIcon(item.toolName)}</span>

                {/* Label */}
                <span className={`text-xs flex-1 truncate ${
                  item.status === 'running'
                    ? 'text-text-primary'
                    : item.status === 'error'
                    ? 'text-red-400'
                    : 'text-text-secondary'
                }`}>
                  {item.label}
                </span>

                {/* Duration */}
                {item.durationMs !== undefined && (
                  <span className="text-xs text-text-muted flex-shrink-0">
                    {formatDuration(item.durationMs)}
                  </span>
                )}
              </div>

              {/* Build log lines */}
              {item.toolName === 'run_build' && item.buildLines && item.buildLines.length > 0 && (
                <div className="ml-9 mb-1 px-2 py-1 rounded bg-bg-primary border border-border font-mono text-xs text-text-muted max-h-[80px] overflow-y-auto">
                  {item.buildLines.map((line, i) => (
                    <div key={i} className="leading-relaxed">{line}</div>
                  ))}
                </div>
              )}
            </div>
          ))}
          <div ref={bottomRef} />
        </div>
      )}
    </div>
  );
}
