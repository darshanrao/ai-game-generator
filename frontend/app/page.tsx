'use client';

import { useState, useCallback } from 'react';
import ChatPanel from '@/components/ChatPanel';
import GamePreview from '@/components/GamePreview';
import { generateGame, getGameUrl, APIError } from '@/lib/api';

type Status = 'idle' | 'generating' | 'success' | 'error';

export default function Home() {
  const [status, setStatus] = useState<Status>('idle');
  const [message, setMessage] = useState<string>('');
  const [gameUrl, setGameUrl] = useState<string | null>(null);
  const [refreshKey, setRefreshKey] = useState(0);

  const handleSubmit = useCallback(async (prompt: string) => {
    setStatus('generating');
    setMessage('');
    setGameUrl(null);

    try {
      const response = await generateGame(prompt);

      if (response.status === 'success' && response.game_url) {
        setStatus('success');
        setMessage(response.message);
        setGameUrl(getGameUrl(response.game_url));
      } else {
        setStatus('error');
        setMessage(response.message || 'Failed to generate game');
      }
    } catch (error) {
      setStatus('error');
      if (error instanceof APIError) {
        setMessage(error.message);
      } else {
        setMessage('An unexpected error occurred. Please try again.');
      }
    }
  }, []);

  const handleRefresh = useCallback(() => {
    setRefreshKey((prev) => prev + 1);
  }, []);

  // Add refresh key to gameUrl to force iframe reload
  const gameUrlWithRefresh = gameUrl ? `${gameUrl}?refresh=${refreshKey}` : null;

  return (
    <div className="h-screen flex overflow-hidden">
      {/* Left Panel - Chat */}
      <div className="w-[400px] min-w-[350px] max-w-[450px] flex-shrink-0">
        <ChatPanel
          onSubmit={handleSubmit}
          isLoading={status === 'generating'}
          status={status}
          message={message}
        />
      </div>

      {/* Right Panel - Game Preview */}
      <div className="flex-1 min-w-0">
        <GamePreview
          gameUrl={gameUrlWithRefresh}
          isLoading={status === 'generating'}
          onRefresh={gameUrl ? handleRefresh : undefined}
        />
      </div>
    </div>
  );
}
