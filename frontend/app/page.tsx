'use client';

import { useState, useCallback, useRef, useEffect } from 'react';
import ChatPanel from '@/components/ChatPanel';
import GamePreview from '@/components/GamePreview';
import TokenGate from '@/components/TokenGate';
import { streamChat, getGameUrl, APIError, ChatMessage } from '@/lib/api';
import { ActivityItem } from '@/components/ActivityFeed';

interface GameSession {
  gameId: string | null;
  gameUrl: string | null;
  messages: ChatMessage[];
  status: 'idle' | 'generating' | 'ready' | 'error';
}

export default function Home() {
  // Token auth — persisted in localStorage
  const [token, setToken] = useState<string | null>(null);
  const [tokenError, setTokenError] = useState(false);

  useEffect(() => {
    const stored = localStorage.getItem('access_token');
    if (stored) setToken(stored);
  }, []);

  const handleToken = useCallback((t: string) => {
    setToken(t);
    setTokenError(false);
    localStorage.setItem('access_token', t);
  }, []);

  const [session, setSession] = useState<GameSession>({
    gameId: null,
    gameUrl: null,
    messages: [],
    status: 'idle'
  });
  const [refreshKey, setRefreshKey] = useState(0);
  const [activityItems, setActivityItems] = useState<ActivityItem[]>([]);
  const [currentTurn, setCurrentTurn] = useState(0);

  // Use refs to always get current values (avoids stale closure in useCallback)
  const gameIdRef = useRef<string | null>(null);
  gameIdRef.current = session.gameId;
  const tokenRef = useRef<string | null>(null);
  tokenRef.current = token;

  // AbortController ref — cancelled when component unmounts or a new submit starts
  const abortRef = useRef<AbortController | null>(null);

  // Cancel any in-flight stream when the component unmounts
  useEffect(() => {
    return () => { abortRef.current?.abort(); };
  }, []);

  const handleSubmit = useCallback(async (message: string) => {
    // Cancel any previous in-flight stream
    abortRef.current?.abort();
    const controller = new AbortController();
    abortRef.current = controller;

    // Optimistic user message
    const userMessage: ChatMessage = {
      role: 'user',
      content: message,
      timestamp: new Date().toISOString()
    };

    setSession(prev => ({
      ...prev,
      status: 'generating',
      messages: [...prev.messages, userMessage]
    }));
    setActivityItems([]);
    setCurrentTurn(0);

    const currentGameId = gameIdRef.current;

    try {
      for await (const event of streamChat(message, currentGameId ?? undefined, controller.signal, tokenRef.current ?? undefined)) {
        switch (event.type) {
          case 'game_created':
            gameIdRef.current = event.game_id!;
            setSession(prev => ({ ...prev, gameId: event.game_id! }));
            break;

          case 'turn_start':
            setCurrentTurn(event.turn!);
            break;

          case 'tool_call':
            setActivityItems(prev => [...prev, {
              id: event.tool_use_id ?? `${event.turn}-${event.tool_name}`,
              type: 'tool',
              toolName: event.tool_name,
              label: event.description!,
              status: 'running',
              turn: event.turn!
            }]);
            break;

          case 'tool_result': {
            const itemId = event.tool_use_id ?? `${event.turn}-${event.tool_name}`;
            setActivityItems(prev => prev.map(item =>
              item.id === itemId
                ? { ...item, status: event.success ? 'done' : 'error', durationMs: event.duration_ms }
                : item
            ));
            break;
          }

          case 'build_log':
            setActivityItems(prev => {
              const lastBuildIdx = [...prev].reverse().findIndex(
                i => i.toolName === 'run_build' && i.status === 'running'
              );
              if (lastBuildIdx === -1) return prev;
              const realIdx = prev.length - 1 - lastBuildIdx;
              return prev.map((item, idx) =>
                idx === realIdx
                  ? { ...item, buildLines: [...(item.buildLines ?? []), event.line!] }
                  : item
              );
            });
            break;

          case 'done':
            setSession({
              gameId: event.game_id!,
              gameUrl: event.game_url ? getGameUrl(event.game_url) : null,
              messages: (event.messages as ChatMessage[]) ?? [],
              status: event.status === 'success' ? 'ready' : 'error'
            });
            setRefreshKey(prev => prev + 1);
            break;

          case 'error':
            setSession(prev => ({
              ...prev,
              status: 'error',
              messages: [...prev.messages, {
                role: 'assistant',
                content: `Error: ${event.message}`,
                timestamp: new Date().toISOString()
              }]
            }));
            break;
        }
      }
    } catch (error) {
      // Ignore intentional cancellation (unmount / new submit)
      if (error instanceof Error && error.name === 'AbortError') return;

      // Wrong token — clear it and show the gate again
      if (error instanceof APIError && error.status === 401) {
        localStorage.removeItem('access_token');
        setToken(null);
        setTokenError(true);
        setSession(prev => ({ ...prev, status: 'idle' }));
        return;
      }

      const errorMessage = error instanceof APIError
        ? error.message
        : 'An unexpected error occurred. Please try again.';

      setSession(prev => ({
        ...prev,
        status: 'error',
        messages: [...prev.messages, {
          role: 'assistant',
          content: `Error: ${errorMessage}`,
          timestamp: new Date().toISOString()
        }]
      }));
    }
  }, []); // No dependencies needed since we use refs

  const handleRefresh = useCallback(() => {
    setRefreshKey(prev => prev + 1);
  }, []);

  const handleNewGame = useCallback(() => {
    setSession({
      gameId: null,
      gameUrl: null,
      messages: [],
      status: 'idle'
    });
    setActivityItems([]);
    setCurrentTurn(0);
    setRefreshKey(0);
  }, []);

  // Add refresh key to gameUrl to force iframe reload
  const gameUrlWithRefresh = session.gameUrl
    ? `${session.gameUrl}?refresh=${refreshKey}`
    : null;

  // Show token gate if no token is stored
  if (!token) {
    return <TokenGate onToken={handleToken} error={tokenError} />;
  }

  return (
    <div className="h-screen flex overflow-hidden">
      {/* Left Panel - Chat */}
      <div className="w-[400px] min-w-[350px] max-w-[450px] flex-shrink-0">
        <ChatPanel
          messages={session.messages}
          onSubmit={handleSubmit}
          isLoading={session.status === 'generating'}
          onNewGame={handleNewGame}
          activityItems={activityItems}
          currentTurn={currentTurn}
          onChangeToken={() => {
            localStorage.removeItem('access_token');
            setToken(null);
            setTokenError(false);
          }}
        />
      </div>

      {/* Right Panel - Game Preview */}
      <div className="flex-1 min-w-0">
        <GamePreview
          gameUrl={gameUrlWithRefresh}
          isLoading={session.status === 'generating'}
          onRefresh={session.gameUrl ? handleRefresh : undefined}
        />
      </div>
    </div>
  );
}
