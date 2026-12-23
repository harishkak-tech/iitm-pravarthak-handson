import React from 'react';
import { sendOnEnter } from './chat.js';

export default function ChatInput({ value, disabled, ...props }) {
  return <div className="chatInput">
    <textarea {...props} value={value} disabled={disabled} onKeyDown={sendOnEnter} />
    <button type="submit" disabled={disabled || !value.trim()} aria-label="Send question"
      title="Send (Enter) · Shift+Enter for a new line">
      <svg aria-hidden="true" width="22" height="22" viewBox="0 0 24 24" fill="none"
        stroke="currentColor" strokeWidth="2.25" strokeLinecap="round" strokeLinejoin="round">
        <path d="M12 20V4M5 11l7-7 7 7" />
      </svg>
    </button>
  </div>;
}
