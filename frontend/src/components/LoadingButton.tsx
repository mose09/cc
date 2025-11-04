import React from 'react';

interface LoadingButtonProps {
  loading: boolean;
  onClick: () => void;
  children: React.ReactNode;
  disabled?: boolean;
}

export function LoadingButton({ loading, onClick, children, disabled }: LoadingButtonProps) {
  return (
    <button onClick={onClick} disabled={loading || disabled}>
      {loading ? <div className="spinner" /> : null}
      {children}
    </button>
  );
}
