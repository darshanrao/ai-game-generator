'use client';

import { useState, FormEvent } from 'react';
import { KeyRound, Sparkles } from 'lucide-react';
import { verifyToken } from '@/lib/api';

interface TokenGateProps {
  onToken: (token: string) => void;
  error?: boolean;
}

export default function TokenGate({ onToken, error: externalError }: TokenGateProps) {
  const [value, setValue] = useState('');
  const [checking, setChecking] = useState(false);
  const [invalid, setInvalid] = useState(false);

  const handleSubmit = async (e: FormEvent) => {
    e.preventDefault();
    if (!value.trim() || checking) return;

    setChecking(true);
    setInvalid(false);
    const ok = await verifyToken(value.trim());
    setChecking(false);

    if (ok) {
      onToken(value.trim());
    } else {
      setInvalid(true);
      setValue('');
    }
  };

  const showError = invalid || externalError;

  return (
    <div className="h-screen w-full flex items-center justify-center bg-bg-primary">
      <div className="w-full max-w-sm px-6">
        {/* Logo */}
        <div className="flex flex-col items-center gap-3 mb-8">
          <div className="p-3 rounded-2xl bg-accent-primary/20">
            <Sparkles className="w-8 h-8 text-accent-primary" />
          </div>
          <h1 className="text-xl font-semibold text-text-primary">AI Game Generator</h1>
          <p className="text-sm text-text-muted text-center">
            Enter your access key to continue
          </p>
        </div>

        {/* Form */}
        <form onSubmit={handleSubmit} className="space-y-3">
          <div className="relative">
            <KeyRound className="absolute left-3 top-1/2 -translate-y-1/2 w-4 h-4 text-text-muted" />
            <input
              type="password"
              value={value}
              onChange={e => { setValue(e.target.value); setInvalid(false); }}
              placeholder="Access key"
              autoFocus
              disabled={checking}
              className={`w-full pl-10 pr-4 py-3 rounded-xl bg-bg-secondary border text-text-primary
                          placeholder-text-muted text-sm
                          focus:outline-none focus:ring-2 focus:ring-accent-primary/50 focus:border-accent-primary
                          disabled:opacity-50 transition-all duration-200
                          ${showError ? 'border-red-500' : 'border-border'}`}
            />
          </div>

          {showError && (
            <p className="text-xs text-red-400 px-1">Incorrect access key. Try again.</p>
          )}

          <button
            type="submit"
            disabled={!value.trim() || checking}
            className="w-full py-3 rounded-xl bg-accent-primary hover:bg-accent-secondary
                       disabled:bg-bg-hover disabled:cursor-not-allowed
                       text-white text-sm font-medium
                       transition-colors duration-200"
          >
            {checking ? 'Checking...' : 'Unlock'}
          </button>
        </form>
      </div>
    </div>
  );
}
