'use client';

import { useState, useCallback, useRef, useEffect } from 'react';
import ChatPanel from '@/components/ChatPanel';
import GamePreview from '@/components/GamePreview';
import { streamChat, getGameUrl, APIError, ChatMessage } from '@/lib/api';
import { ActivityItem } from '@/components/ActivityFeed';

interface GameSession {
  gameId: string | null;
  gameUrl: string | null;
  messages: ChatMessage[];
  status: 'idle' | 'generating' | 'ready' | 'error';
}

export default function Home() {
  const [session, setSession] = useState<GameSession>({
    gameId: null,
    gameUrl: null,
    messages: [],
    status: 'idle'
  });
  const [refreshKey, setRefreshKey] = useState(0);
  const [activityItems, setActivityItems] = useState<ActivityItem[]>([]);
  const [currentTurn, setCurrentTurn] = useState(0);

  // Use ref to always get current gameId (avoids stale closure)
  const gameIdRef = useRef<string | null>(null);
  gameIdRef.current = session.gameId;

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
      for await (const event of streamChat(message, currentGameId ?? undefined, controller.signal)) {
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
