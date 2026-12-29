import React, { useState } from 'react';
import { useAuth } from '../../context/AuthContext';
import api from '../../services/api';
import { Button } from '../../components/common/Button';

export const FirstLoginWelcome: React.FC = () => {
  const { user, refreshUser } = useAuth();
  const [busy, setBusy] = useState(false);
  if (!user || user.role !== 'CUSTOMER' || user.welcome_completed) return null;

  const continueToDashboard = async () => {
    setBusy(true);
    try {
      await api.post('/auth/welcome-complete');
      await refreshUser();
    } finally {
      setBusy(false);
    }
  };

  return <div className="fixed inset-0 z-50 flex items-center justify-center bg-harbor-950/60 p-4" role="dialog" aria-modal="true" aria-labelledby="first-login-title">
    <section className="w-full max-w-lg rounded-2xl border border-stonegrey-300 bg-white p-6 shadow-2xl">
      <div className="text-xs font-bold uppercase tracking-widest text-brass-700">FreightQuote AI customer portal</div>
      <h2 id="first-login-title" className="mt-2 text-2xl font-bold text-harbor-900">Welcome, {user.full_name}</h2>
      <p className="mt-2 text-sm text-harbor-600">Create a shipment request, review dataset-supported route options, and manage the quotation. Customs documents and weather assessments are available when you need them.</p>
      <ol className="mt-4 list-inside list-decimal space-y-2 text-sm text-harbor-800">
        <li>Enter your ports and cargo information.</li>
        <li>Review available route options and their limitations.</li>
        <li>Generate, review, and respond to your quotation.</li>
      </ol>
      <Button variant="primary" className="mt-5 w-full" loading={busy} onClick={() => void continueToDashboard()}>Continue to dashboard</Button>
    </section>
  </div>;
};
