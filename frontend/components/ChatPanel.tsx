'use client';

import { useState, FormEvent } from 'react';
import { Send, Sparkles, AlertCircle, CheckCircle2 } from 'lucide-react';
import LoadingSpinner from './LoadingSpinner';

interface ChatPanelProps {
  onSubmit: (prompt: string) => void;
  isLoading: boolean;
  status: 'idle' | 'generating' | 'success' | 'error';
  message?: string;
}

export default function ChatPanel({ onSubmit, isLoading, status, message }: ChatPanelProps) {
  const [prompt, setPrompt] = useState('');

  const handleSubmit = (e: FormEvent) => {
    e.preventDefault();
    if (prompt.trim() && !isLoading) {
      onSubmit(prompt.trim());
    }
  };

  const placeholderExamples = [
    'Create a snake game with arrow key controls',
    'Build a pong game for two players',
    'Make a breakout game with colorful bricks',
    'Create a simple platformer with jumping',
  ];

  const randomPlaceholder = placeholderExamples[Math.floor(Math.random() * placeholderExamples.length)];

  return (
    <div className="flex flex-col h-full bg-bg-secondary border-r border-border">
      {/* Header */}
      <div className="p-6 border-b border-border">
        <div className="flex items-center gap-3">
          <div className="p-2 rounded-lg bg-accent-primary/20">
            <Sparkles className="w-6 h-6 text-accent-primary" />
          </div>
          <div>
            <h1 className="text-lg font-semibold text-text-primary">AI Game Generator</h1>
            <p className="text-sm text-text-muted">Describe your game idea</p>
          </div>
        </div>
      </div>

      {/* Status Area */}
      <div className="flex-1 p-6 overflow-y-auto">
        {status === 'idle' && (
          <div className="space-y-4 animate-fade-in">
            <div className="p-4 rounded-lg bg-bg-tertiary border border-border">
              <h3 className="text-sm font-medium text-text-primary mb-2">How it works</h3>
              <ol className="text-sm text-text-secondary space-y-2 list-decimal list-inside">
                <li>Describe the game you want to create</li>
                <li>AI generates the game code</li>
                <li>Play your game in the preview panel</li>
              </ol>
            </div>
            <div className="p-4 rounded-lg bg-bg-tertiary border border-border">
              <h3 className="text-sm font-medium text-text-primary mb-2">Example prompts</h3>
              <ul className="text-sm text-text-muted space-y-1">
                {placeholderExamples.map((example, i) => (
                  <li 
                    key={i} 
                    className="cursor-pointer hover:text-accent-secondary transition-colors"
                    onClick={() => setPrompt(example)}
                  >
                    &quot;{example}&quot;
                  </li>
                ))}
              </ul>
            </div>
          </div>
        )}

        {status === 'generating' && (
          <div className="flex flex-col items-center justify-center h-full gap-6">
            <LoadingSpinner size={56} />
            <div className="text-center space-y-2">
              <p className="text-text-primary font-medium">Generating your game...</p>
              <p className="text-sm text-text-muted max-w-xs">
                This may take 30-60 seconds. The AI is writing code, building, and fixing any errors.
              </p>
            </div>
          </div>
        )}

        {status === 'success' && message && (
          <div className="animate-fade-in">
            <div className="p-4 rounded-lg bg-success/10 border border-success/30 flex items-start gap-3">
              <CheckCircle2 className="w-5 h-5 text-success flex-shrink-0 mt-0.5" />
              <div>
                <p className="text-sm font-medium text-success">Game Generated!</p>
                <p className="text-sm text-text-secondary mt-1">{message}</p>
              </div>
            </div>
          </div>
        )}

        {status === 'error' && message && (
          <div className="animate-fade-in">
            <div className="p-4 rounded-lg bg-error/10 border border-error/30 flex items-start gap-3">
              <AlertCircle className="w-5 h-5 text-error flex-shrink-0 mt-0.5" />
              <div>
                <p className="text-sm font-medium text-error">Generation Failed</p>
                <p className="text-sm text-text-secondary mt-1">{message}</p>
              </div>
            </div>
          </div>
        )}
      </div>

      {/* Input Area */}
      <form onSubmit={handleSubmit} className="p-4 border-t border-border">
        <div className="relative">
          <textarea
            value={prompt}
            onChange={(e) => setPrompt(e.target.value)}
            placeholder={randomPlaceholder}
            disabled={isLoading}
            rows={3}
            className="w-full px-4 py-3 pr-14 rounded-xl bg-bg-tertiary border border-border 
                       text-text-primary placeholder-text-muted resize-none
                       focus:outline-none focus:ring-2 focus:ring-accent-primary/50 focus:border-accent-primary
                       disabled:opacity-50 disabled:cursor-not-allowed
                       transition-all duration-200"
            onKeyDown={(e) => {
              if (e.key === 'Enter' && !e.shiftKey) {
                e.preventDefault();
                handleSubmit(e);
              }
            }}
          />
          <button
            type="submit"
            disabled={!prompt.trim() || isLoading}
            className="absolute right-3 bottom-3 p-2.5 rounded-lg 
                       bg-accent-primary hover:bg-accent-secondary 
                       disabled:bg-bg-hover disabled:cursor-not-allowed
                       transition-all duration-200 group"
          >
            <Send className="w-5 h-5 text-white group-disabled:text-text-muted" />
          </button>
        </div>
        <p className="text-xs text-text-muted mt-2 px-1">
          Press Enter to send, Shift+Enter for new line
        </p>
      </form>
    </div>
  );
}

