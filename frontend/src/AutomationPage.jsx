import React, { useState } from 'react';
import { sendSavingsTargetEmail } from './api.js';
import LabNav from './LabNav.jsx';

const formatAmount = new Intl.NumberFormat('en-AU', { style: 'currency', currency: 'AUD' });

export default function AutomationPage() {
  const [send, setSend] = useState({ status: 'idle' });
  const sending = send.status === 'sending';

  async function handleSend() {
    if (sending) return;
    setSend({ status: 'sending' });
    try {
      setSend({ status: 'complete', result: await sendSavingsTargetEmail() });
    } catch (error) {
      setSend({ status: 'error', message: error.message });
    }
  }

  return (
    <main className="page-shell">
      <LabNav page="automation" />
      <header className="page-header">
        <h1>Email automation</h1>
        <p className="intro">Find the largest fictional savings target in the Test table and email the result to your configured inbox.</p>
      </header>

      <section className="panel evaluation-controls" aria-label="Demo email controls">
        <button type="button" onClick={handleSend} disabled={sending}>
          {sending ? 'Sending…' : 'Email me the largest savings target'}
        </button>
        <div role="status">
          {sending && <p>Reading the current targets and sending the email.</p>}
          {send.status === 'complete' && (
            <p>
              The mail server accepted the email. Check your inbox.
              {' '}Largest target was AUD {formatAmount.format(Number(send.result.amount))}
              {' '}({send.result.clients.join(', ')}).
            </p>
          )}
        </div>
        {send.status === 'error' && <p className="error" role="alert">{send.message}</p>}
      </section>
    </main>
  );
}
