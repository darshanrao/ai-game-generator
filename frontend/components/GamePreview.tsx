'use client';

import { Gamepad2, RefreshCw } from 'lucide-react';
import LoadingSpinner from './LoadingSpinner';

interface GamePreviewProps {
  gameUrl: string | null;
  isLoading: boolean;
  onRefresh?: () => void;
}

export default function GamePreview({ gameUrl, isLoading, onRefresh }: GamePreviewProps) {
  return (
    <div className="flex flex-col h-full bg-bg-primary">
      {/* Header */}
      <div className="flex items-center justify-between px-6 py-4 border-b border-border bg-bg-secondary">
        <div className="flex items-center gap-3">
          <div className="p-2 rounded-lg bg-bg-tertiary">
            <Gamepad2 className="w-5 h-5 text-text-secondary" />
          </div>
          <span className="text-sm font-medium text-text-primary">Game Preview</span>
        </div>
        {gameUrl && onRefresh && (
          <button
            onClick={onRefresh}
            className="p-2 rounded-lg hover:bg-bg-tertiary transition-colors group"
            title="Refresh game"
          >
            <RefreshCw className="w-4 h-4 text-text-muted group-hover:text-text-primary transition-colors" />
          </button>
        )}
      </div>

      {/* Content */}
      <div className="flex-1 relative">
        {isLoading ? (
          <div className="absolute inset-0 flex items-center justify-center bg-bg-primary">
            <div className="text-center space-y-6">
              <LoadingSpinner size={64} />
              <div className="space-y-2">
                <p className="text-lg font-medium text-text-primary">Building your game...</p>
                <p className="text-sm text-text-muted max-w-sm">
                  The AI is writing TypeScript code, compiling with Vite, and fixing any build errors.
                </p>
              </div>
              <div className="flex justify-center gap-1">
                {[0, 1, 2].map((i) => (
                  <div
                    key={i}
                    className="w-2 h-2 rounded-full bg-accent-primary animate-pulse"
                    style={{ animationDelay: `${i * 200}ms` }}
                  />
                ))}
              </div>
            </div>
          </div>
        ) : gameUrl ? (
          <iframe
            src={gameUrl}
            className="w-full h-full border-0"
            title="Game Preview"
            sandbox="allow-scripts allow-same-origin"
          />
        ) : (
          <div className="absolute inset-0 flex items-center justify-center">
            <div className="text-center space-y-6 max-w-md px-8">
              <div className="relative">
                <div className="w-24 h-24 mx-auto rounded-2xl bg-bg-secondary border border-border flex items-center justify-center">
                  <Gamepad2 className="w-12 h-12 text-text-muted" />
                </div>
                <div className="absolute -top-1 -right-1 w-6 h-6 rounded-full bg-accent-primary/20 flex items-center justify-center">
                  <span className="text-accent-primary text-xs">AI</span>
                </div>
              </div>
              <div className="space-y-3">
                <h2 className="text-xl font-semibold text-text-primary">
                  No game yet
                </h2>
                <p className="text-text-secondary leading-relaxed">
                  Describe the game you want to create in the chat panel on the left, 
                  and your playable game will appear here.
                </p>
              </div>
              <div className="grid grid-cols-2 gap-3 text-left">
                {[
                  { icon: '🐍', name: 'Snake', desc: 'Classic arcade' },
                  { icon: '🏓', name: 'Pong', desc: 'Two-player' },
                  { icon: '🧱', name: 'Breakout', desc: 'Brick breaker' },
                  { icon: '🦘', name: 'Platformer', desc: 'Jump & run' },
                ].map((game) => (
                  <div
                    key={game.name}
                    className="p-3 rounded-lg bg-bg-secondary border border-border hover:border-accent-primary/30 transition-colors"
                  >
                    <span className="text-2xl">{game.icon}</span>
                    <p className="text-sm font-medium text-text-primary mt-1">{game.name}</p>
                    <p className="text-xs text-text-muted">{game.desc}</p>
                  </div>
                ))}
              </div>
            </div>
          </div>
        )}
      </div>
    </div>
  );
}

