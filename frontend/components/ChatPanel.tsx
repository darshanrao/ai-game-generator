'use client';

import { useState, FormEvent, useRef, useEffect } from 'react';
import { Send, Sparkles, User, Bot, RotateCcw, KeyRound } from 'lucide-react';
import ReactMarkdown from 'react-markdown';
import remarkGfm from 'remark-gfm';
import LoadingSpinner from './LoadingSpinner';
import ActivityFeed, { ActivityItem } from './ActivityFeed';
import { ChatMessage } from '@/lib/api';

interface ChatPanelProps {
  messages: ChatMessage[];
  onSubmit: (message: string) => void;
  isLoading: boolean;
  onNewGame: () => void;
  activityItems?: ActivityItem[];
  currentTurn?: number;
  onChangeToken?: () => void;
}

function MessageBubble({ message }: { message: ChatMessage }) {
  const isUser = message.role === 'user';
  
  return (
    <div className={`flex gap-3 ${isUser ? 'flex-row-reverse' : ''}`}>
      {/* Avatar */}
      <div className={`flex-shrink-0 w-8 h-8 rounded-full flex items-center justify-center ${
        isUser ? 'bg-accent-primary' : 'bg-accent-secondary'
      }`}>
        {isUser ? (
          <User className="w-4 h-4 text-white" />
        ) : (
          <Bot className="w-4 h-4 text-white" />
        )}
      </div>
      
      {/* Message Content */}
      <div className={`max-w-[80%] ${isUser ? 'text-right' : 'w-full'}`}>
        <div className={`inline-block px-4 py-2.5 rounded-2xl ${
          isUser
            ? 'bg-accent-primary text-white rounded-br-md'
            : 'bg-bg-tertiary text-text-primary rounded-bl-md border border-border w-full'
        }`}>
          {isUser ? (
            <p className="text-sm whitespace-pre-wrap">{message.content}</p>
          ) : (
            <div className="text-sm prose-chat">
              <ReactMarkdown
                remarkPlugins={[remarkGfm]}
                components={{
                  h2: ({ children }) => <p className="text-sm font-semibold text-text-primary mt-2 mb-1 first:mt-0">{children}</p>,
                  h3: ({ children }) => <p className="text-sm font-medium text-text-primary mt-1.5 mb-0.5">{children}</p>,
                  p: ({ children }) => <p className="text-sm text-text-primary mb-1.5 last:mb-0 leading-relaxed">{children}</p>,
                  ul: ({ children }) => <ul className="text-sm text-text-primary space-y-0.5 ml-3 mb-1.5">{children}</ul>,
                  ol: ({ children }) => <ol className="text-sm text-text-primary space-y-0.5 ml-3 mb-1.5 list-decimal">{children}</ol>,
                  li: ({ children }) => <li className="text-sm text-text-primary flex gap-1.5"><span className="text-accent-secondary mt-1 flex-shrink-0">•</span><span>{children}</span></li>,
                  strong: ({ children }) => <strong className="font-semibold text-text-primary">{children}</strong>,
                  code: ({ children }) => <code className="px-1 py-0.5 rounded bg-bg-primary text-accent-secondary font-mono text-xs">{children}</code>,
                  hr: () => <hr className="border-border my-2" />,
                }}
              >
                {message.content}
              </ReactMarkdown>
            </div>
          )}
        </div>
        <p className="text-xs text-text-muted mt-1 px-1">
          {new Date(message.timestamp).toLocaleTimeString([], {
            hour: '2-digit',
            minute: '2-digit'
          })}
        </p>
      </div>
    </div>
  );
}

function WelcomeScreen({ onExampleClick }: { onExampleClick: (example: string) => void }) {
  const examples = [
    'Create a snake game with arrow key controls',
    'Build a flappy bird clone with spacebar to flap',
    'Make a breakout game with colorful bricks',
    'Create a simple platformer with jumping',
  ];

  return (
    <div className="space-y-4 animate-fade-in">
      <div className="p-4 rounded-lg bg-bg-tertiary border border-border">
        <h3 className="text-sm font-medium text-text-primary mb-2">How it works</h3>
        <ol className="text-sm text-text-secondary space-y-2 list-decimal list-inside">
          <li>Describe the game you want to create</li>
          <li>AI generates the game code</li>
          <li>Play and provide feedback to refine</li>
        </ol>
      </div>
      <div className="p-4 rounded-lg bg-bg-tertiary border border-border">
        <h3 className="text-sm font-medium text-text-primary mb-2">Example prompts</h3>
        <ul className="text-sm text-text-muted space-y-1">
          {examples.map((example) => (
            <li
              key={example}
              className="cursor-pointer hover:text-accent-secondary transition-colors"
              onClick={() => onExampleClick(example)}
            >
              &quot;{example}&quot;
            </li>
          ))}
        </ul>
      </div>
    </div>
  );
}

export default function ChatPanel({ messages, onSubmit, isLoading, onNewGame, activityItems = [], currentTurn = 0, onChangeToken }: ChatPanelProps) {
  const [input, setInput] = useState('');
  const messagesEndRef = useRef<HTMLDivElement>(null);
  const inputRef = useRef<HTMLTextAreaElement>(null);

  // Auto-scroll to bottom when new messages arrive
  useEffect(() => {
    messagesEndRef.current?.scrollIntoView({ behavior: 'smooth' });
  }, [messages, isLoading]);

  // Focus input after loading completes
  useEffect(() => {
    if (!isLoading) {
      inputRef.current?.focus();
    }
  }, [isLoading]);

  const handleSubmit = (e: FormEvent) => {
    e.preventDefault();
    if (input.trim() && !isLoading) {
      onSubmit(input.trim());
      setInput('');
    }
  };

  const handleExampleClick = (example: string) => {
    setInput(example);
    inputRef.current?.focus();
  };

  const hasMessages = messages.length > 0;

  return (
    <div className="flex flex-col h-full bg-bg-secondary border-r border-border">
      {/* Header */}
      <div className="p-4 border-b border-border">
        <div className="flex items-center justify-between">
          <div className="flex items-center gap-3">
            <div className="p-2 rounded-lg bg-accent-primary/20">
              <Sparkles className="w-5 h-5 text-accent-primary" />
            </div>
            <div>
              <h1 className="text-base font-semibold text-text-primary">AI Game Generator</h1>
              <p className="text-xs text-text-muted">
                {hasMessages ? 'Chat to refine your game' : 'Describe your game idea'}
              </p>
            </div>
          </div>
          <div className="flex items-center gap-1">
            {hasMessages && (
              <button
                onClick={onNewGame}
                disabled={isLoading}
                className="p-2 rounded-lg hover:bg-bg-tertiary transition-colors disabled:opacity-50"
                title="Start new game"
              >
                <RotateCcw className="w-4 h-4 text-text-muted" />
              </button>
            )}
            {onChangeToken && (
              <button
                onClick={onChangeToken}
                className="p-2 rounded-lg hover:bg-bg-tertiary transition-colors"
                title="Change access key"
              >
                <KeyRound className="w-4 h-4 text-text-muted" />
              </button>
            )}
          </div>
        </div>
      </div>

      {/* Messages Area */}
      <div className="flex-1 overflow-y-auto p-4">
        {!hasMessages ? (
          <WelcomeScreen onExampleClick={handleExampleClick} />
        ) : (
          <div className="space-y-4">
            {messages.map((message) => (
              <MessageBubble key={`${message.role}-${message.timestamp}`} message={message} />
            ))}
            
            {/* Loading indicator with activity feed */}
            {isLoading && (
              <div className="flex gap-3">
                <div className="flex-shrink-0 w-8 h-8 rounded-full bg-accent-secondary flex items-center justify-center">
                  <Bot className="w-4 h-4 text-white" />
                </div>
                <div className="flex-1 min-w-0">
                  {activityItems.length > 0 ? (
                    <ActivityFeed
                      items={activityItems}
                      currentTurn={currentTurn}
                      maxTurns={30}
                    />
                  ) : (
                    <div className="flex items-center gap-2 px-4 py-2.5 rounded-2xl rounded-bl-md bg-bg-tertiary border border-border">
                      <LoadingSpinner size={16} />
                      <span className="text-sm text-text-muted">Starting...</span>
                    </div>
                  )}
                </div>
              </div>
            )}
            
            <div ref={messagesEndRef} />
          </div>
        )}
      </div>

      {/* Input Area */}
      <form onSubmit={handleSubmit} className="p-4 border-t border-border">
        <div className="relative">
          <textarea
            ref={inputRef}
            value={input}
            onChange={(e) => setInput(e.target.value)}
            placeholder={hasMessages ? "Describe what to change..." : "Describe your game idea..."}
            disabled={isLoading}
            rows={2}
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
            disabled={!input.trim() || isLoading}
            className="absolute right-3 bottom-3 p-2.5 rounded-lg 
                       bg-accent-primary hover:bg-accent-secondary 
                       disabled:bg-bg-hover disabled:cursor-not-allowed
                       transition-all duration-200 group"
          >
            <Send className="w-4 h-4 text-white group-disabled:text-text-muted" />
          </button>
        </div>
        <p className="text-xs text-text-muted mt-2 px-1">
          {hasMessages 
            ? "Describe changes or issues to refine the game" 
            : "Press Enter to send, Shift+Enter for new line"
          }
        </p>
      </form>
    </div>
  );
}
