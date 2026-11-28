export type DeliverableFormat =
  | 'live_feed'
  | 'csv_export'
  | 'deal_memo_pdf'
  | 'gis_map_overlay'
  | 'newsletter_brief';

export type CountyName =
  | 'Davidson (Nashville)'
  | 'Williamson (Franklin/Brentwood)'
  | 'Rutherford (Murfreesboro)'
  | 'Wilson (Mt. Juliet/Lebanon)'
  | 'Sumner (Hendersonville/Gallatin)'
  | 'Maury (Columbia/Spring Hill)';

export type AssetClass =
  | 'Retail'
  | 'Industrial / Flex'
  | 'Office'
  | 'Mixed-Use'
  | 'Multifamily / STR'
  | 'Special Purpose / Repurpose';

export type UseCaseTag =
  | 'Repurpose Investment'
  | 'Short-Term Rental (STR)'
  | 'Prime Commercial'
  | 'Mixed-Use / Value-Add'
  | 'Off-Market Distressed';

export type SourceChannel =
  | 'Craigslist Off-Market'
  | 'Local Broker / Pocket'
  | 'Local Blog / News'
  | 'LoopNet Alert'
  | 'Crexi Alert'
  | 'Facebook Group Alert'
  | 'County Records';

export type CredibilityTier =
  | 'High - Verified Owner/Broker'
  | 'Medium - Active Local Poster'
  | 'Low - Unverified / Re-wholesaler';

export interface AudienceLexicon {
  nicheName: string;
  targetWords: string[];
  bannedWords: string[];
  brandSignature: string;
  investorAppUrl: string;
  exitRealtyUrl: string;
  marketLeaderUrl: string;
}

export interface ScoutBot {
  id: string;
  name: string;
  description: string;
  counties: CountyName[];
  assetClasses: AssetClass[];
  useCases: UseCaseTag[];
  sources: SourceChannel[];
  minCredibility: 'high_only' | 'high_and_medium' | 'all';
  minScore: number;
  defaultDeliverable: DeliverableFormat;
  scheduleCadence: 'Daily 7:00 AM CT' | 'Weekdays 7:00 AM CT' | 'Weekly Mondays' | 'On-Demand';
  lexicon: AudienceLexicon;
  updatedAt: string;
}

export interface DealRecord {
  id: string;
  property: string;
  address: string;
  county: CountyName;
  submarket: string;
  assetClass: AssetClass;
  useCases: UseCaseTag[];
  source: SourceChannel;
  askingPrice: number;
  sqFt: number;
  compPerSqFt: number;
  estCapRatePct: number;
  zoningStr: string;
  credibility: CredibilityTier;
  contact: string;
  listingUrl: string;
  thesis: string;
  foundDate: string;
  lat: number;
  lng: number;
}

export interface ScoredDeal extends DealRecord {
  askPerSqFt: number;
  compDeltaPct: number;
  dealScore: number;
  scoreBreakdown: {
    compDiscount: number;
    location: number;
    yieldUpside: number;
    credibility: number;
  };
}

export interface BotRunLog {
  id: string;
  botId: string;
  botName: string;
  ranAt: string;
  deliverable: DeliverableFormat;
  matchedCount: number;
  topScore: number;
  estTokenCostUsd: number;
}

export type PlanTierId = 'proof_trial' | 'pro_scout' | 'agency_coop';

export interface PlanTierConfig {
  id: PlanTierId;
  name: string;
  priceLabel: string;
  tagline: string;
  maxBots: number;
  monthlyRunCredits: number;
  allowedDeliverables: DeliverableFormat[];
  stripeEnvKey?: 'VITE_STRIPE_PRO_URL' | 'VITE_STRIPE_AGENCY_URL';
}

export interface UserAccountState {
  uid: string;
  email: string;
  displayName: string;
  mode: 'firebase' | 'local_workspace';
  tier: PlanTierId;
  runsUsedThisMonth: number;
}
