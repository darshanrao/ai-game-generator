'use client';

import { useState, useCallback } from 'react';
import ChatPanel from '@/components/ChatPanel';
import GamePreview from '@/components/GamePreview';
import { sendMessage, getGameUrl, APIError, ChatMessage } from '@/lib/api';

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

  const handleSubmit = useCallback(async (message: string) => {
    // Add optimistic user message to UI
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

    try {
      const response = await sendMessage(message, session.gameId ?? undefined);

      setSession(prev => ({
        gameId: response.game_id,
        gameUrl: response.game_url ? getGameUrl(response.game_url) : null,
        messages: response.messages, // Use server's authoritative message list
        status: response.status === 'success' ? 'ready' : 'error'
      }));
      
      // Reset refresh key to reload iframe with new build
      setRefreshKey(0);
    } catch (error) {
      const errorMessage = error instanceof APIError 
        ? error.message 
        : 'An unexpected error occurred. Please try again.';

      // Add error message to chat
      const errorChatMessage: ChatMessage = {
        role: 'assistant',
        content: `Error: ${errorMessage}`,
        timestamp: new Date().toISOString()
      };

      setSession(prev => ({
        ...prev,
        status: 'error',
        messages: [...prev.messages, errorChatMessage]
      }));
    }
  }, [session.gameId]);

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
