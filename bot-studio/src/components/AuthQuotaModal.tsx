import React, { useState } from 'react';
import { CheckCircle2, CreditCard, Flame, LogOut, Shield, X } from 'lucide-react';
import { PLAN_TIERS } from '../data/middleTnDeals';
import {
  isFirebaseConfigured,
  logOutFirebase,
  registerWithEmail,
  signInWithEmail,
  signInWithGoogle,
} from '../lib/firebase';
import { PlanTierId, UserAccountState } from '../types';

interface Props {
  open: boolean;
  onClose: () => void;
  account: UserAccountState;
  onChangeTier: (tier: PlanTierId) => Promise<void>;
}

export const AuthQuotaModal: React.FC<Props> = ({ open, onClose, account, onChangeTier }) => {
  const [email, setEmail] = useState('');
  const [password, setPassword] = useState('');
  const [authError, setAuthError] = useState('');
  const [busy, setBusy] = useState(false);

  if (!open) return null;

  const handleAuth = async (action: 'login' | 'register' | 'google') => {
    setAuthError('');
    setBusy(true);
    try {
      if (action === 'google') await signInWithGoogle();
      else if (action === 'login') await signInWithEmail(email, password);
      else await registerWithEmail(email, password);
      onClose();
    } catch (err) {
      setAuthError(err instanceof Error ? err.message : 'Authentication failed');
    } finally {
      setBusy(false);
    }
  };

  const handleTierAction = async (tierId: PlanTierId) => {
    const cfg = PLAN_TIERS[tierId];
    const stripeUrl = cfg.stripeEnvKey
      ? (import.meta.env[cfg.stripeEnvKey] as string | undefined)
      : undefined;

    if (stripeUrl && account.tier !== tierId) {
      window.open(stripeUrl, '_blank', 'noopener,noreferrer');
      return;
    }
    await onChangeTier(tierId);
  };

  return (
    <div className="modal-backdrop no-print" onClick={onClose}>
      <div className="modal-card" onClick={(e) => e.stopPropagation()}>
        <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', marginBottom: 14 }}>
          <h2 style={{ margin: 0, fontSize: 18, display: 'flex', alignItems: 'center', gap: 8 }}>
            <Shield size={18} color="#38bdf8" /> Account, Firebase Sync & Tier Quotas
          </h2>
          <button className="btn" onClick={onClose}>
            <X size={15} />
          </button>
        </div>

        {/* Firebase Status */}
        <div
          style={{
            padding: 14,
            borderRadius: 12,
            background: '#182235',
            border: '1px solid #26334d',
            marginBottom: 18,
          }}
        >
          <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', marginBottom: 8 }}>
            <strong style={{ fontSize: 13, display: 'flex', alignItems: 'center', gap: 6 }}>
              <Flame size={15} color={isFirebaseConfigured ? '#10b981' : '#f59e0b'} />
              {isFirebaseConfigured ? 'Firebase Auth & Firestore Connected' : 'Local Workspace Mode (Firebase Keys Ready to Plug In)'}
            </strong>
            <span className={`pill ${isFirebaseConfigured ? 'green' : ''}`}>
              {account.email}
            </span>
          </div>

          {isFirebaseConfigured ? (
            account.mode === 'firebase' ? (
              <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center' }}>
                <span style={{ fontSize: 12, color: '#94a3b8' }}>
                  Signed in as <strong>{account.displayName}</strong>. Saved bots, runs & credits sync live to Firestore.
                </span>
                <button className="btn danger" onClick={() => logOutFirebase()}>
                  <LogOut size={14} /> Sign Out
                </button>
              </div>
            ) : (
              <div style={{ display: 'flex', flexDirection: 'column', gap: 10 }}>
                <div className="form-grid">
                  <input
                    className="input"
                    type="email"
                    placeholder="Email address"
                    value={email}
                    onChange={(e) => setEmail(e.target.value)}
                  />
                  <input
                    className="input"
                    type="password"
                    placeholder="Password"
                    value={password}
                    onChange={(e) => setPassword(e.target.value)}
                  />
                </div>
                {authError && <div style={{ color: '#fca5a5', fontSize: 12 }}>{authError}</div>}
                <div style={{ display: 'flex', gap: 8, flexWrap: 'wrap' }}>
                  <button className="btn primary" disabled={busy} onClick={() => handleAuth('login')}>
                    Sign In
                  </button>
                  <button className="btn" disabled={busy} onClick={() => handleAuth('register')}>
                    Create Account
                  </button>
                  <button className="btn success" disabled={busy} onClick={() => handleAuth('google')}>
                    Continue with Google
                  </button>
                </div>
              </div>
            )
          ) : (
            <p style={{ margin: 0, fontSize: 12, color: '#94a3b8', lineHeight: 1.5 }}>
              Your bots, run history, and credits are currently saved locally in your browser. To enable live multi-user cloud accounts, copy <code>.env.example</code> → <code>.env.local</code> with your Firebase Web App credentials and deploy <code>firestore.rules</code>.
            </p>
          )}
        </div>

        {/* Tier Plans */}
        <h3 style={{ margin: '0 0 4px', fontSize: 15, display: 'flex', alignItems: 'center', gap: 6 }}>
          <CreditCard size={15} color="#a78bfa" /> Proof-First Access Tiers (Optional Stripe Upgrade)
        </h3>
        <p style={{ margin: 0, fontSize: 12, color: '#94a3b8' }}>
          Switch tiers below to test quota gating locally, or plug in Stripe Payment Links in <code>.env.local</code> for live billing.
        </p>

        <div className="tier-grid">
          {Object.values(PLAN_TIERS).map((t) => {
            const isCurrent = account.tier === t.id;
            return (
              <div key={t.id} className={`tier-box ${isCurrent ? 'current' : ''}`}>
                <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center' }}>
                  <strong>{t.name}</strong>
                  {isCurrent && <CheckCircle2 size={16} color="#10b981" />}
                </div>
                <div style={{ fontSize: 18, fontWeight: 800, color: '#38bdf8' }}>{t.priceLabel}</div>
                <div style={{ fontSize: 12, color: '#94a3b8', lineHeight: 1.4 }}>{t.tagline}</div>
                <ul style={{ margin: '4px 0 8px', paddingLeft: 16, fontSize: 12, color: '#cbd5e1' }}>
                  <li>Up to {t.maxBots === 99 ? 'Unlimited' : t.maxBots} custom bots</li>
                  <li>{t.monthlyRunCredits} monthly runs</li>
                  <li>{t.allowedDeliverables.length} / 5 deliverable formats</li>
                </ul>
                <button
                  className={`btn ${isCurrent ? '' : 'primary'}`}
                  style={{ marginTop: 'auto' }}
                  disabled={isCurrent}
                  onClick={() => handleTierAction(t.id)}
                >
                  {isCurrent ? 'Active Plan' : `Activate ${t.name}`}
                </button>
              </div>
            );
          })}
        </div>
      </div>
    </div>
  );
};
