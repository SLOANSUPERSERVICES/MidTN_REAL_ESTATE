import {
  collection,
  deleteDoc,
  doc,
  getDoc,
  getDocs,
  increment,
  orderBy,
  query,
  setDoc,
  updateDoc,
} from 'firebase/firestore';
import { DEFAULT_SCOUT_BOTS } from '../data/middleTnDeals';
import { BotRunLog, PlanTierId, ScoutBot, UserAccountState } from '../types';
import { db, isFirebaseConfigured } from './firebase';

const STORAGE_KEYS = {
  bots: 'mtn_studio_bots_v1',
  runs: 'mtn_studio_runs_v1',
  account: 'mtn_studio_account_v1',
};

export function loadLocalAccount(): UserAccountState {
  try {
    const raw = localStorage.getItem(STORAGE_KEYS.account);
    if (raw) return JSON.parse(raw) as UserAccountState;
  } catch {
    // ignore
  }
  return {
    uid: 'local-cameron',
    email: 'cameron_sloan@outlook.com',
    displayName: 'Cameron Sloan (TN #355570)',
    mode: 'local_workspace',
    tier: 'pro_scout',
    runsUsedThisMonth: 3,
  };
}

export function saveLocalAccount(account: UserAccountState): void {
  localStorage.setItem(STORAGE_KEYS.account, JSON.stringify(account));
}

export async function loadUserAccount(
  uid: string,
  email: string,
  displayName: string,
): Promise<UserAccountState> {
  if (!isFirebaseConfigured || !db) {
    return loadLocalAccount();
  }
  const ref = doc(db, 'users', uid);
  const snap = await getDoc(ref);
  if (snap.exists()) {
    const data = snap.data();
    return {
      uid,
      email: (data.email as string) || email,
      displayName: (data.displayName as string) || displayName,
      mode: 'firebase',
      tier: (data.tier as PlanTierId) || 'proof_trial',
      runsUsedThisMonth: Number(data.runsUsedThisMonth || 0),
    };
  }
  const fresh: UserAccountState = {
    uid,
    email,
    displayName,
    mode: 'firebase',
    tier: 'proof_trial',
    runsUsedThisMonth: 0,
  };
  await setDoc(ref, fresh);
  return fresh;
}

export async function updateUserTier(uid: string, tier: PlanTierId): Promise<void> {
  if (!isFirebaseConfigured || !db) {
    const acct = loadLocalAccount();
    saveLocalAccount({ ...acct, tier });
    return;
  }
  await updateDoc(doc(db, 'users', uid), { tier });
}

export async function loadUserBots(uid: string): Promise<ScoutBot[]> {
  if (!isFirebaseConfigured || !db) {
    try {
      const raw = localStorage.getItem(STORAGE_KEYS.bots);
      if (raw) return JSON.parse(raw) as ScoutBot[];
    } catch {
      // ignore
    }
    localStorage.setItem(STORAGE_KEYS.bots, JSON.stringify(DEFAULT_SCOUT_BOTS));
    return DEFAULT_SCOUT_BOTS;
  }

  const snap = await getDocs(collection(db, 'users', uid, 'bots'));
  if (snap.empty) {
    for (const bot of DEFAULT_SCOUT_BOTS) {
      await setDoc(doc(db, 'users', uid, 'bots', bot.id), bot);
    }
    return DEFAULT_SCOUT_BOTS;
  }
  return snap.docs.map((d) => d.data() as ScoutBot);
}

export async function saveUserBot(uid: string, bot: ScoutBot): Promise<void> {
  if (!isFirebaseConfigured || !db) {
    const existing = await loadUserBots(uid);
    const idx = existing.findIndex((b) => b.id === bot.id);
    const next = idx >= 0 ? existing.map((b) => (b.id === bot.id ? bot : b)) : [bot, ...existing];
    localStorage.setItem(STORAGE_KEYS.bots, JSON.stringify(next));
    return;
  }
  await setDoc(doc(db, 'users', uid, 'bots', bot.id), bot);
}

export async function deleteUserBot(uid: string, botId: string): Promise<void> {
  if (!isFirebaseConfigured || !db) {
    const existing = await loadUserBots(uid);
    localStorage.setItem(
      STORAGE_KEYS.bots,
      JSON.stringify(existing.filter((b) => b.id !== botId)),
    );
    return;
  }
  await deleteDoc(doc(db, 'users', uid, 'bots', botId));
}

export async function loadRunHistory(uid: string): Promise<BotRunLog[]> {
  if (!isFirebaseConfigured || !db) {
    try {
      const raw = localStorage.getItem(STORAGE_KEYS.runs);
      if (raw) return JSON.parse(raw) as BotRunLog[];
    } catch {
      // ignore
    }
    return [];
  }
  const q = query(collection(db, 'users', uid, 'runs'), orderBy('ranAt', 'desc'));
  const snap = await getDocs(q);
  return snap.docs.map((d) => d.data() as BotRunLog);
}

export async function recordBotRun(uid: string, run: BotRunLog): Promise<void> {
  if (!isFirebaseConfigured || !db) {
    const existing = await loadRunHistory(uid);
    localStorage.setItem(STORAGE_KEYS.runs, JSON.stringify([run, ...existing].slice(0, 50)));
    const acct = loadLocalAccount();
    saveLocalAccount({ ...acct, runsUsedThisMonth: acct.runsUsedThisMonth + 1 });
    return;
  }
  await setDoc(doc(db, 'users', uid, 'runs', run.id), run);
  await updateDoc(doc(db, 'users', uid), { runsUsedThisMonth: increment(1) });
}
