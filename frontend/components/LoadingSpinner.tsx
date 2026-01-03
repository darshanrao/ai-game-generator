'use client';

import { Loader2 } from 'lucide-react';

interface LoadingSpinnerProps {
  size?: number;
  message?: string;
}

export default function LoadingSpinner({ size = 48, message }: LoadingSpinnerProps) {
  return (
    <div className="flex flex-col items-center justify-center gap-4">
      <div className="relative">
        <Loader2 
          size={size} 
          className="animate-spin text-accent-primary" 
        />
        <div 
          className="absolute inset-0 rounded-full animate-pulse-glow"
          style={{ width: size, height: size }}
        />
      </div>
      {message && (
        <p className="text-text-secondary text-sm animate-fade-in">
          {message}
        </p>
      )}
    </div>
  );
}

