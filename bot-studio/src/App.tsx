import React, { useEffect, useMemo, useState } from 'react';
import { onAuthStateChanged } from 'firebase/auth';
import {
  Bot,
  Clock,
  Play,
  Plus,
  Save,
  Sparkles,
  Trash2,
  UserCheck,
  Zap,
} from 'lucide-react';
import { AuthQuotaModal } from './components/AuthQuotaModal';
import { DeliverableViewer } from './components/DeliverableViewer';
import { DEFAULT_SCOUT_BOTS, MIDDLE_TN_DEALS, PLAN_TIERS } from './data/middleTnDeals';
import {
  deleteUserBot,
  loadLocalAccount,
  loadRunHistory,
  loadUserAccount,
  loadUserBots,
  recordBotRun,
  saveUserBot,
  updateUserTier,
} from './lib/botStore';
import { auth, isFirebaseConfigured } from './lib/firebase';
import { runScoutBot } from './lib/scoutEngine';
import {
  AssetClass,
  BotRunLog,
  CountyName,
  DeliverableFormat,
  PlanTierId,
  ScoutBot,
  SourceChannel,
  UseCaseTag,
  UserAccountState,
} from './types';

const ALL_COUNTIES: CountyName[] = [
  'Davidson (Nashville)',
  'Williamson (Franklin/Brentwood)',
  'Rutherford (Murfreesboro)',
  'Wilson (Mt. Juliet/Lebanon)',
  'Sumner (Hendersonville/Gallatin)',
  'Maury (Columbia/Spring Hill)',
];

const ALL_ASSETS: AssetClass[] = [
  'Retail',
  'Industrial / Flex',
  'Office',
  'Mixed-Use',
  'Multifamily / STR',
  'Special Purpose / Repurpose',
];

const ALL_USE_CASES: UseCaseTag[] = [
  'Repurpose Investment',
  'Short-Term Rental (STR)',
  'Prime Commercial',
  'Mixed-Use / Value-Add',
  'Off-Market Distressed',
];

const ALL_SOURCES: SourceChannel[] = [
  'Craigslist Off-Market',
  'Local Broker / Pocket',
  'Local Blog / News',
  'LoopNet Alert',
  'Crexi Alert',
  'Facebook Group Alert',
  'County Records',
];

function toggleItem<T>(list: T[], item: T): T[] {
  return list.includes(item) ? list.filter((i) => i !== item) : [...list, item];
}

export function App() {
  const [account, setAccount] = useState<UserAccountState>(() => loadLocalAccount());
  const [bots, setBots] = useState<ScoutBot[]>(DEFAULT_SCOUT_BOTS);
  const [selectedBotId, setSelectedBotId] = useState<string>(DEFAULT_SCOUT_BOTS[0].id);
  const [draftBot, setDraftBot] = useState<ScoutBot>(DEFAULT_SCOUT_BOTS[0]);
  const [activeFormat, setActiveFormat] = useState<DeliverableFormat>('live_feed');
  const [runs, setRuns] = useState<BotRunLog[]>([]);
  const [modalOpen, setModalOpen] = useState(false);
  const [statusToast, setStatusToast] = useState('');

  const tier = PLAN_TIERS[account.tier];

  // Hydrate Firebase Auth or Local Workspace
  useEffect(() => {
    const hydrate = async (acct: UserAccountState) => {
      setAccount(acct);
      const [loadedBots, loadedRuns] = await Promise.all([
        loadUserBots(acct.uid),
        loadRunHistory(acct.uid),
      ]);
      if (loadedBots.length > 0) {
        setBots(loadedBots);
        setSelectedBotId(loadedBots[0].id);
        setDraftBot(loadedBots[0]);
        setActiveFormat(loadedBots[0].defaultDeliverable);
      }
      setRuns(loadedRuns);
    };

    if (isFirebaseConfigured && auth) {
      return onAuthStateChanged(auth, async (fbUser) => {
        if (fbUser) {
          const acct = await loadUserAccount(
            fbUser.uid,
            fbUser.email || 'user@firebase.app',
            fbUser.displayName || 'Investor Account',
          );
          await hydrate(acct);
        } else {
          await hydrate(loadLocalAccount());
        }
      });
    } else {
      void hydrate(loadLocalAccount());
    }
  }, []);

  const flashToast = (msg: string) => {
    setStatusToast(msg);
    setTimeout(() => setStatusToast(''), 2800);
  };

  const matchedDeals = useMemo(() => runScoutBot(draftBot, MIDDLE_TN_DEALS), [draftBot]);

  const handleSelectBot = (bot: ScoutBot) => {
    setSelectedBotId(bot.id);
    setDraftBot(bot);
    const fmt = tier.allowedDeliverables.includes(bot.defaultDeliverable)
      ? bot.defaultDeliverable
      : 'live_feed';
    setActiveFormat(fmt);
  };

  const handleNewBot = () => {
    if (bots.length >= tier.maxBots) {
      flashToast(`Bot limit reached (${tier.maxBots}) on ${tier.name}. Upgrade to add more.`);
      setModalOpen(true);
      return;
    }
    const fresh: ScoutBot = {
      id: `bot-${Date.now()}`,
      name: 'New Middle TN Niche Scout',
      description: 'Custom off-market & commercial scout tailored to a specific buyer lexicon.',
      counties: ['Davidson (Nashville)', 'Williamson (Franklin/Brentwood)'],
      assetClasses: ['Mixed-Use', 'Retail', 'Industrial / Flex'],
      useCases: ['Prime Commercial', 'Repurpose Investment'],
      sources: ['Local Broker / Pocket', 'Craigslist Off-Market', 'Crexi Alert'],
      minCredibility: 'high_and_medium',
      minScore: 72,
      defaultDeliverable: 'live_feed',
      scheduleCadence: 'Daily 7:00 AM CT',
      lexicon: {
        nicheName: 'Middle TN Value-Add Commercial Investors',
        targetWords: ['basis per SF', 'historical comp spread', 'verified broker OM', 'zoning upside'],
        bannedWords: ['Act now!', 'Hot deal!!', 'Book a call'],
        brandSignature: 'Cameron Sloan (TN Lic #355570) — EXIT Realty Bob Lamb & Associates • 615-900-5609',
        investorAppUrl: 'https://ai.studio/apps/5a2c048a-6613-4e4b-96f8-7cd6ef6d4224',
        exitRealtyUrl: 'https://sloansuperservices.github.io/MidTN_REAL_ESTATE/',
        marketLeaderUrl: 'https://sloansuperservices.github.io/MidTN_REAL_ESTATE/#buybox',
      },
      updatedAt: new Date().toISOString().slice(0, 10),
    };
    setDraftBot(fresh);
    setSelectedBotId(fresh.id);
    setActiveFormat('live_feed');
  };

  const handleSaveBot = async () => {
    const updated: ScoutBot = { ...draftBot, updatedAt: new Date().toISOString().slice(0, 10) };
    await saveUserBot(account.uid, updated);
    const nextBots = await loadUserBots(account.uid);
    setBots(nextBots);
    setDraftBot(updated);
    flashToast(`Saved "${updated.name}"`);
  };

  const handleDeleteBot = async () => {
    if (bots.length <= 1) {
      flashToast('Keep at least one active scout bot in your workspace.');
      return;
    }
    await deleteUserBot(account.uid, draftBot.id);
    const nextBots = await loadUserBots(account.uid);
    setBots(nextBots);
    if (nextBots[0]) handleSelectBot(nextBots[0]);
    flashToast('Bot deleted');
  };

  const handleRunBot = async () => {
    if (account.runsUsedThisMonth >= tier.monthlyRunCredits) {
      flashToast('Monthly run credit limit reached. Upgrade tier to continue.');
      setModalOpen(true);
      return;
    }
    const runLog: BotRunLog = {
      id: `run-${Date.now()}`,
      botId: draftBot.id,
      botName: draftBot.name,
      ranAt: new Date().toISOString(),
      deliverable: activeFormat,
      matchedCount: matchedDeals.length,
      topScore: matchedDeals[0]?.dealScore ?? 0,
      estTokenCostUsd: Number((0.012 + matchedDeals.length * 0.004).toFixed(3)),
    };
    await recordBotRun(account.uid, runLog);
    const [updatedRuns] = await Promise.all([loadRunHistory(account.uid)]);
    setRuns(updatedRuns);
    setAccount((prev) => ({ ...prev, runsUsedThisMonth: prev.runsUsedThisMonth + 1 }));
    flashToast(
      `Scout run complete: ${matchedDeals.length} vetted deals (~$${runLog.estTokenCostUsd} est. model cost)`,
    );
  };

  const handleChangeTier = async (newTier: PlanTierId) => {
    await updateUserTier(account.uid, newTier);
    setAccount((prev) => ({ ...prev, tier: newTier }));
    flashToast(`Switched to ${PLAN_TIERS[newTier].name}`);
  };

  const creditPct = Math.min(100, Math.round((account.runsUsedThisMonth / tier.monthlyRunCredits) * 100));

  return (
    <div className="studio-shell">
      {/* Top Navigation */}
      <header className="topbar no-print">
        <div className="brand">
          <div className="brand-badge">
            <Bot size={20} />
          </div>
          <div>
            <h1>Middle TN Custom Scout Bot Studio</h1>
            <p>Specialized Off-Market & Commercial Scouts • Multi-Format Deliverables • Audience Lexicon Engine</p>
          </div>
        </div>

        <div className="topbar-actions">
          {statusToast && <span className="pill green">{statusToast}</span>}
          <a href="../" className="btn" style={{ textDecoration: 'none' }}>
            ← Deal Desk
          </a>
          <a
            href="https://ai.studio/apps/5a2c048a-6613-4e4b-96f8-7cd6ef6d4224"
            target="_blank"
            rel="noreferrer"
            className="btn"
            style={{ textDecoration: 'none' }}
          >
            Investor App
          </a>
          <span className="pill purple">
            <Zap size={13} /> {tier.name} ({account.runsUsedThisMonth}/{tier.monthlyRunCredits} runs)
          </span>
          <button className="btn" onClick={() => setModalOpen(true)}>
            <UserCheck size={14} /> Account & Quotas
          </button>
        </div>
      </header>

      <div className="workspace-grid">
        {/* Left Sidebar: Saved Bots + Quotas + Run History */}
        <aside className="sidebar no-print">
          <div>
            <div className="section-label">
              <span>Saved Scout Bots ({bots.length}/{tier.maxBots === 99 ? '∞' : tier.maxBots})</span>
              <button className="btn" style={{ padding: '4px 8px', fontSize: 11 }} onClick={handleNewBot}>
                <Plus size={12} /> New
              </button>
            </div>
            <div className="bot-list">
              {bots.map((b) => (
                <button
                  key={b.id}
                  className={`bot-item ${selectedBotId === b.id ? 'active' : ''}`}
                  onClick={() => handleSelectBot(b)}
                >
                  <div className="bot-item-title">{b.name}</div>
                  <div className="bot-item-meta">
                    <span>{b.scheduleCadence}</span>
                    <span>Min {b.minScore}</span>
                  </div>
                </button>
              ))}
            </div>
          </div>

          <div className="quota-card">
            <div className="section-label" style={{ marginBottom: 4 }}>
              <span>Monthly Run Credits</span>
              <span style={{ color: '#38bdf8' }}>{creditPct}%</span>
            </div>
            <div style={{ fontSize: 12, color: '#cbd5e1' }}>
              <strong>{account.runsUsedThisMonth}</strong> of <strong>{tier.monthlyRunCredits}</strong> runs used
            </div>
            <div className="progress-track">
              <div className="progress-fill" style={{ width: `${creditPct}%` }} />
            </div>
            <div style={{ fontSize: 11, color: '#94a3b8', marginBottom: 8 }}>
              Avg foundation-model run cost: ~$0.02–$0.04/run
            </div>
            <button className="btn primary" style={{ width: '100%' }} onClick={() => setModalOpen(true)}>
              Manage Plan & Firebase Sync
            </button>
          </div>

          <div>
            <div className="section-label">
              <span>Recent Bot Runs ({runs.length})</span>
            </div>
            {runs.length === 0 ? (
              <div style={{ fontSize: 12, color: '#64748b' }}>
                Click <strong>Run Scout Now</strong> to log your first run & calculate token cost.
              </div>
            ) : (
              <div style={{ display: 'flex', flexDirection: 'column', gap: 6 }}>
                {runs.slice(0, 6).map((r) => (
                  <div
                    key={r.id}
                    style={{
                      padding: '8px 10px',
                      borderRadius: 8,
                      background: '#182235',
                      border: '1px solid #26334d',
                      fontSize: 11.5,
                    }}
                  >
                    <div style={{ fontWeight: 700, color: '#e2e8f0' }}>{r.botName}</div>
                    <div style={{ color: '#94a3b8', display: 'flex', justifyContent: 'space-between', marginTop: 3 }}>
                      <span>{r.matchedCount} deals • Top {r.topScore}</span>
                      <span>~${r.estTokenCostUsd}</span>
                    </div>
                  </div>
                ))}
              </div>
            )}
          </div>
        </aside>

        {/* Main Workspace */}
        <main className="main-pane">
          {/* Bot Configurator */}
          <section className="card no-print">
            <div className="card-header">
              <h2 className="card-title">
                <Sparkles size={16} color="#38bdf8" /> Scout Bot Configurator & Audience Lexicon
              </h2>
              <div style={{ display: 'flex', gap: 8, flexWrap: 'wrap' }}>
                <button className="btn danger" onClick={handleDeleteBot}>
                  <Trash2 size={14} /> Delete
                </button>
                <button className="btn" onClick={handleSaveBot}>
                  <Save size={14} /> Save Bot
                </button>
                <button className="btn primary" onClick={handleRunBot}>
                  <Play size={14} /> Run Scout Now
                </button>
              </div>
            </div>

            <div className="form-grid" style={{ marginBottom: 14 }}>
              <div className="field">
                <label>Bot Name</label>
                <input
                  className="input"
                  value={draftBot.name}
                  onChange={(e) => setDraftBot({ ...draftBot, name: e.target.value })}
                />
              </div>

              <div className="field">
                <label>Automation Cadence</label>
                <select
                  className="select"
                  value={draftBot.scheduleCadence}
                  onChange={(e) =>
                    setDraftBot({
                      ...draftBot,
                      scheduleCadence: e.target.value as ScoutBot['scheduleCadence'],
                    })
                  }
                >
                  <option value="Daily 7:00 AM CT">Daily 7:00 AM CT</option>
                  <option value="Weekdays 7:00 AM CT">Weekdays 7:00 AM CT</option>
                  <option value="Weekly Mondays">Weekly Mondays</option>
                  <option value="On-Demand">On-Demand</option>
                </select>
              </div>

              <div className="field">
                <label>Credibility Gate</label>
                <select
                  className="select"
                  value={draftBot.minCredibility}
                  onChange={(e) =>
                    setDraftBot({
                      ...draftBot,
                      minCredibility: e.target.value as ScoutBot['minCredibility'],
                    })
                  }
                >
                  <option value="high_only">High Only (Verified Owner / Broker)</option>
                  <option value="high_and_medium">High + Medium (Filter Unverified Wholesalers)</option>
                  <option value="all">All Posters (Unfiltered)</option>
                </select>
              </div>

              <div className="field">
                <label>Min Deal Score ({draftBot.minScore}/100)</label>
                <input
                  type="range"
                  min={50}
                  max={90}
                  value={draftBot.minScore}
                  onChange={(e) => setDraftBot({ ...draftBot, minScore: Number(e.target.value) })}
                />
              </div>
            </div>

            <div className="form-grid" style={{ marginBottom: 14 }}>
              <div className="field">
                <label>Target Middle TN Counties</label>
                <div className="chip-group">
                  {ALL_COUNTIES.map((c) => (
                    <button
                      key={c}
                      className={`chip ${draftBot.counties.includes(c) ? 'selected' : ''}`}
                      onClick={() =>
                        setDraftBot({ ...draftBot, counties: toggleItem(draftBot.counties, c) })
                      }
                    >
                      {c.split(' ')[0]}
                    </button>
                  ))}
                </div>
              </div>

              <div className="field">
                <label>Asset Classes</label>
                <div className="chip-group">
                  {ALL_ASSETS.map((a) => (
                    <button
                      key={a}
                      className={`chip ${draftBot.assetClasses.includes(a) ? 'selected' : ''}`}
                      onClick={() =>
                        setDraftBot({
                          ...draftBot,
                          assetClasses: toggleItem(draftBot.assetClasses, a),
                        })
                      }
                    >
                      {a}
                    </button>
                  ))}
                </div>
              </div>

              <div className="field">
                <label>Special Use Cases</label>
                <div className="chip-group">
                  {ALL_USE_CASES.map((u) => (
                    <button
                      key={u}
                      className={`chip ${draftBot.useCases.includes(u) ? 'selected' : ''}`}
                      onClick={() =>
                        setDraftBot({ ...draftBot, useCases: toggleItem(draftBot.useCases, u) })
                      }
                    >
                      {u}
                    </button>
                  ))}
                </div>
              </div>

              <div className="field">
                <label>Monitored Sources (Web / Email Alerts)</label>
                <div className="chip-group">
                  {ALL_SOURCES.map((s) => (
                    <button
                      key={s}
                      className={`chip ${draftBot.sources.includes(s) ? 'selected' : ''}`}
                      onClick={() =>
                        setDraftBot({ ...draftBot, sources: toggleItem(draftBot.sources, s) })
                      }
                    >
                      {s}
                    </button>
                  ))}
                </div>
              </div>
            </div>

            {/* Audience Lexicon Customizer */}
            <div
              style={{
                borderTop: '1px solid #26334d',
                paddingTop: 14,
                display: 'grid',
                gridTemplateColumns: 'repeat(auto-fit, minmax(240px, 1fr))',
                gap: 12,
              }}
            >
              <div className="field">
                <label>Target Audience Niche (Newsletter Voice)</label>
                <input
                  className="input"
                  value={draftBot.lexicon.nicheName}
                  onChange={(e) =>
                    setDraftBot({
                      ...draftBot,
                      lexicon: { ...draftBot.lexicon, nicheName: e.target.value },
                    })
                  }
                />
              </div>

              <div className="field">
                <label>Target Audience Words (Comma-Separated)</label>
                <input
                  className="input"
                  value={draftBot.lexicon.targetWords.join(', ')}
                  onChange={(e) =>
                    setDraftBot({
                      ...draftBot,
                      lexicon: {
                        ...draftBot.lexicon,
                        targetWords: e.target.value
                          .split(',')
                          .map((s) => s.trim())
                          .filter(Boolean),
                      },
                    })
                  }
                />
              </div>

              <div className="field">
                <label>Banned Pushy / Sales Phrases</label>
                <input
                  className="input"
                  value={draftBot.lexicon.bannedWords.join(', ')}
                  onChange={(e) =>
                    setDraftBot({
                      ...draftBot,
                      lexicon: {
                        ...draftBot.lexicon,
                        bannedWords: e.target.value
                          .split(',')
                          .map((s) => s.trim())
                          .filter(Boolean),
                      },
                    })
                  }
                />
              </div>
            </div>
          </section>

          {/* Deliverable Viewer */}
          <DeliverableViewer
            bot={draftBot}
            deals={matchedDeals}
            activeFormat={activeFormat}
            onSelectFormat={setActiveFormat}
            tier={tier}
            onOpenUpgrade={() => setModalOpen(true)}
          />

          <footer className="no-print" style={{ fontSize: 12, color: '#64748b', display: 'flex', justifyContent: 'space-between', alignItems: 'center' }}>
            <span style={{ display: 'flex', alignItems: 'center', gap: 6 }}>
              <Clock size={13} /> Synced with Middle TN Real Estate Deal Engine • Notion CRM & KPI Board Ready
            </span>
            <span>{account.mode === 'firebase' ? 'Cloud Sync: Firestore' : 'Storage: Local Workspace (Firebase Ready)'}</span>
          </footer>
        </main>
      </div>

      <AuthQuotaModal
        open={modalOpen}
        onClose={() => setModalOpen(false)}
        account={account}
        onChangeTier={handleChangeTier}
      />
    </div>
  );
}

export default App;
