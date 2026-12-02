export type ExperienceMode = "simple" | "pro";
export type AppTab = "play" | "library" | "studio" | "engine" | "settings";
export type ThemeId = "lamplight-dark" | "lamplight-paper" | "midnight-slate";
export type LangId = "zh-CN" | "en-US";

export interface HardwareSnapshot {
  os_name: string;
  cpu_name: string;
  cpu_threads: number;
  ram_total_gib: number;
  ram_free_gib: number;
  free_disk_gb: number;
  has_nvidia: boolean;
  gpu_name: string;
  driver_version: string;
  driver_num: number;
  vram_total_mib: number;
  vram_free_mib: number;
  gpu_temp_c: number;
  gpu_power_w: number;
  tier: "S" | "A" | "B" | "C" | "CPU";
  tier_label: string;
  low_spec_recommended: boolean;
  recommended_preset_id: string;
  recommended_preset_label: string;
  recommended_max_context_k: number;
  supports_flash_next_strata: boolean;
}

export interface PreflightCheck {
  id: string;
  name: string;
  ok: boolean;
  level: "ok" | "warn" | "info";
  detail: string;
}

export interface DiagnosisAction {
  id: string;
  label: string;
  action: "enable_low_spec" | "open_engine_downloads" | "open_api_setup" | "run_preflight";
}

export interface EngineDiagnosis {
  code: string;
  engine: string;
  title: string;
  message: string;
  raw_tail?: string;
  actions: DiagnosisAction[];
}

export interface ProviderPreset {
  id: string;
  name: string;
  protocol: string;
  base_url: string;
  default_model: string;
  suggested_models: string[];
  key_hint: string;
  needs_proxy: boolean;
  badge: string;
}

export interface UserSettings {
  api_protocol: string;
  base_url: string;
  api_key: string;
  has_api_key?: boolean;
  model: string;
  custom_models: string[];
  custom_model_paths: string[];
  proxy: string;
  use_proxy: boolean;
  low_spec_mode: "auto" | "on" | "off";
  experience_mode: ExperienceMode;
  onboarding_completed: boolean;
  theme: ThemeId;
  language: LangId;
  temperature: number;
  repetition_penalty: number;
  frequency_penalty: number;
  presence_penalty: number;
  top_p: number;
  top_k: number;
  min_p: number;
  max_tokens: number;
  context_mode: string;
  max_context_k: number;
  keep_recent_messages: number;
  worldbook_scan_depth: number;
  thinking_budget: number;
  auto_summarize: boolean;
  auto_summarize_ratio?: number;
  summarize_prompt?: string;
  auto_optimize_game_cards?: boolean;
  kv_cache_mode: string;
  active_project_id: string;
  favorite_models: string[];
  model_params: Record<string, Record<string, any>>;
}

export interface GameStateResource {
  key: string;
  label: string;
  current: number;
  max: number;
}

export interface GameStateClock {
  name: string;
  current: number;
  max: number;
  kind?: string;
}

export interface GameStateNpc {
  name: string;
  affinity: number;
  relation: string;
  status: string;
  mood: string;
  notes?: string;
}

export interface GameState {
  resources: GameStateResource[];
  attributes: Record<string, any>;
  equipment: Record<string, { name: string; desc?: string }>;
  inventory: Array<{ name: string; qty: number; desc?: string }>;
  npcs: GameStateNpc[];
  quests: Array<{ title: string; status: string; progress?: string }>;
  clocks: GameStateClock[];
  scene: { time?: string; location?: string; condition?: string };
}

export interface ActionChoice {
  index: number;
  text: string;
  dice_skill?: string;
}

export interface DiceRollResult {
  expression: string;
  ruleset: string;
  skill: string;
  rolls: number[];
  kept: number[];
  modifier: number;
  raw_total: number;
  total: number;
  difficulty?: number | null;
  success?: boolean | null;
  tier: string;
  tier_label: string;
  hidden?: boolean;
  game_difficulty?: string;
  difficulty_mod?: number;
  primary_attr?: string;
  primary_rank?: string;
  secondary_attr?: string;
  ability_score?: number;
  scene_mod?: number;
  action_risk?: number;
  success_prob?: number;
  crit_success_prob?: number;
  crit_fail_prob?: number;
  factors?: string[];
  silent_prose?: boolean;
  formula_trace?: Record<string, any>;
}

export interface RuleStatDef {
  key: string;
  label: string;
  kind: "resource" | "attribute" | "derived";
  initial: string;
  min: string;
  max: string;
  formula: string;
  visible: boolean;
  parse_patterns?: string[];
}

export interface RuleDifficultyDef {
  name: string;
  mod: number;
  crit_s_delta: number;
  crit_f_scale: number;
  min_prob: number;
  max_prob: number;
}

export interface RuleActionDomain {
  attr: string;
  aliases: string[];
  keywords: string[];
  base_risk: number;
}

export interface RuleModifierDef {
  id: string;
  name: string;
  enabled: boolean;
  exclusive_group: string;
  condition: string;
  delta: string;
}

export interface RuleStageFallback {
  stage_keywords: string[];
  primary_attr: string;
  secondary_attr: string;
  action_keywords?: string[];
}

export interface RuleTriggersConfig {
  require_history: boolean;
  setup_markers: string[];
  meta_hints: string[];
  skip_stages: string[];
  passive_setup_hints: string[];
  active_override_hints: string[];
  settlement_stages: string[];
  settlement_admin_hints: string[];
  restricted_stages: string[];
  restricted_active_hints: string[];
  high_risk_keywords: string[];
  high_risk_delta: number;
  high_risk_cap: number;
  low_risk_keywords: string[];
  low_risk_delta: number;
  low_risk_floor: number;
  stage_choice_fallbacks: RuleStageFallback[];
}

export interface RuleFormulasConfig {
  ability_score: string;
  advantage: string;
  success_prob: string;
  crit_success_prob: string;
  crit_fail_prob: string;
}

export interface RuleDirectiveConfig {
  hidden: boolean;
  silent_prose: boolean;
  header: string;
  anti_meta_rule: string;
  tier_labels: Record<string, string>;
  tier_descriptions: Record<string, string>;
}

export interface RuleEngineConfig {
  version: number;
  enabled: boolean;
  stats_enabled: boolean;
  judgment_enabled: boolean;
  template_id: string;
  dice_expression: string;
  rank_scores: Record<string, number>;
  stats: RuleStatDef[];
  difficulties: RuleDifficultyDef[];
  default_difficulty: string;
  character_defaults: Array<{ aliases: string[]; attributes: Record<string, any> }>;
  action_domains: RuleActionDomain[];
  triggers: RuleTriggersConfig;
  modifiers: RuleModifierDef[];
  scene_mod_min: number;
  scene_mod_max: number;
  formulas: RuleFormulasConfig;
  directive: RuleDirectiveConfig;
}

export interface RuleTemplateItem {
  id: string;
  name: string;
  description: string;
  rule_engine: RuleEngineConfig;
}

export interface SetupDeckFieldDef {
  key: string;
  label: string;
  kind: "text" | "textarea" | "select";
  default_value: string;
  placeholder?: string;
  options?: string[];
}

export interface SetupDeckOptionCard {
  id: string;
  title: string;
  subtitle?: string;
  badge?: string;
  description?: string;
  avatar?: string;
  avatar_fallback?: string;
  attrs?: Array<{ label: string; value: string }>;
  danger_accent?: boolean;
  when?: Record<string, string | string[]>;
  prompt_text: string;
  custom_fields?: SetupDeckFieldDef[];
}

export interface SetupDeckSection {
  id: string;
  title: string;
  subtitle?: string;
  layout: "cards_2" | "cards_3" | "cards_4" | "pills" | "compact_grid" | "faction_toggle";
  default_option_id: string;
  when?: Record<string, string | string[]>;
  options: SetupDeckOptionCard[];
}

export interface SetupDeckConfig {
  version: number;
  enabled: boolean;
  template_id: string;
  header: {
    title: string;
    subtitle: string;
    cover_url: string;
    badge: string;
    tags: string[];
    accent_danger_when?: Record<string, string | string[]>;
  };
  sections: SetupDeckSection[];
  notes_enabled: boolean;
  notes_label: string;
  notes_placeholder: string;
  notes_prompt_prefix: string;
  prompt_template: string;
  start_button_label: string;
}

export interface QuickReplyItem {
  id?: string;
  label: string;
  content: string;
  auto_send?: boolean;
}

export interface PromptVariableItem {
  key: string;
  label?: string;
  default?: string;
}

export interface SetupDeckTemplateItem {
  id: string;
  name: string;
  description: string;
  setup_deck: SetupDeckConfig;
}

export interface MessageSwipe {
  id: string;
  swipe_idx: number;
  content: string;
  thinking?: string;
  triggered_worldbooks?: Array<any>;
  triggered_cgs?: Array<any>;
  suggested_questions?: ActionChoice[];
}

export interface ChatMessage {
  id: string;
  parent_id?: string;
  role: "user" | "assistant" | "system";
  speaker_card_id?: string;
  speaker_name?: string;
  content: string;
  prompt_content?: string;
  thinking?: string;
  active_swipe_idx?: number;
  swipe_count?: number;
  swipes?: MessageSwipe[];
  state_snapshot?: GameState;
  dice_rolls?: DiceRollResult[];
  images?: string[];
  videos?: string[];
  character_cards?: CharacterCard[];
  triggered_worldbooks?: Array<any>;
  triggered_cgs?: Array<any>;
  suggested_questions?: ActionChoice[];
  is_opening?: boolean;
  interrupted?: boolean;
  timestamp?: number;
}

export interface BranchNode {
  id: string;
  parent_id: string;
  seq: number;
  role: string;
  speaker_name?: string;
  preview: string;
  on_active_branch: boolean;
  has_dice: boolean;
}

export interface AuthorNote {
  content: string;
  depth: number;
  role: string;
  enabled: boolean;
}

export interface GroupConfig {
  enabled: boolean;
  mode: string;
  members: Array<{ card_id: string; enabled: boolean; talkativeness: number }>;
}

export interface ChatSummary {
  id: string;
  title: string;
  project_id: string;
  model: string;
  active_node_id?: string;
  updated_at: number;
  message_count: number;
  has_summary: boolean;
}

export interface ChatFull {
  id: string;
  title: string;
  project_id: string;
  model: string;
  active_node_id: string;
  summary: string;
  summarized_count?: number;
  author_note: AuthorNote;
  group_config: GroupConfig;
  preset_id: string;
  variables: Record<string, any>;
  chat_params?: Record<string, any>;
  active_state: GameState;
  chapters: Array<{ id: string; chapter_num: number; title: string; summary: string }>;
  messages: ChatMessage[];
  context_tokens_est?: number;
  max_context_tokens?: number;
  context_clamped_by_engine?: boolean;
  engine_max_context_tokens?: number;
  auto_summarize_threshold_tokens?: number;
  history_opt_enabled?: boolean;
  history_opt_saved_tokens?: number;
  history_opt_turns?: number;
  is_generating?: boolean;
  partial_text?: string;
  generating_status?: string;
  last_error?: { error?: string; diagnosis?: EngineDiagnosis };
}

export interface WorldbookEntry {
  id: string;
  name: string;
  group: string;
  enabled: boolean;
  constant: boolean;
  keys: string[];
  secondary_keys?: string[];
  selective?: boolean;
  selective_logic?: number;
  match_type: string | number;
  key_region: number;
  value_region: string | number;
  sort: number;
  depth: number;
  probability: number;
  content: string;
}

export interface ProjectData {
  id: string;
  name: string;
  icon?: string;
  avatar?: string;
  description: string;
  detailed_description?: string;
  custom_css?: string;
  author?: string;
  category: string;
  tags: string[];
  ruleset?: "d20" | "d100" | "2d6" | "narrative";
  initial_state?: GameState;
  bundled_cards?: CharacterCard[];
  system_prompt: string;
  system_protocol_prompt?: string;
  prefix: string;
  suffix: string;
  opening_greetings: Array<{ id: string; title: string; content: string; isSandbox?: boolean }>;
  opening_statement?: string;
  simple_mode: boolean;
  cot_enabled: boolean;
  status_panel_enabled: boolean;
  ui_modules: Array<Record<string, any>>;
  world_book: WorldbookEntry[];
  regex_scripts: Array<Record<string, any>>;
  cg_book?: Array<Record<string, any>>;
  guided_meta?: Record<string, any>;
  rule_engine?: RuleEngineConfig;
  setup_deck?: SetupDeckConfig;
  memory_palace: Array<{ title?: string; key?: string; content: string }>;
  quick_replies?: Array<QuickReplyItem | string>;
  prompt_variables?: PromptVariableItem[];
  auto_summarize?: boolean;
  auto_summarize_ratio?: number;
  summarize_prompt?: string;
  auto_optimize_history?: "inherit" | "on" | "off";
  use_global_params: boolean;
  completion_params: Record<string, any>;
  max_context_turns?: number;
  created_at?: number;
  updated_at?: number;
}

export interface CharacterCard {
  id: string;
  name: string;
  avatar?: string;
  description: string;
  personality?: string;
  scenario?: string;
  first_mes?: string;
  tags?: string[];
}

export interface AdvancedScenarioSummary {
  id: string;
  name: string;
  category: string;
  ruleset: "d20" | "d100" | "2d6" | "narrative" | string;
  description: string;
  detailed_description?: string;
  tags: string[];
  opening_greetings: Array<{ id: string; title: string; content: string }>;
  world_book_count: number;
  bundled_cards_count: number;
  group_enabled: boolean;
}

export interface PromptPreset {
  id: string;
  name: string;
  is_default?: boolean;
  temperature?: number;
  top_p?: number;
  max_tokens?: number;
  source?: string;
  custom_blocks?: Array<Record<string, any>>;
}

export interface LocalModelMeta {
  id: string;
  name: string;
  engine: "llama" | "strata";
  supports_vision: boolean;
  gguf_path: string;
  shards_complete: boolean;
  shard_warning: string;
  source_label: string;
  description: string;
}

export interface HFPresetItem {
  id: string;
  series: string;
  series_title: string;
  repo_id: string;
  name: string;
  quant: string;
  engine: string;
  tier: string;
  recommended: boolean;
  not_recommended?: boolean;
  vram_hint: string;
  desc: string;
  installed: boolean;
  total_size_gb: number;
}

export interface HFDownloadTask {
  id: string;
  preset_id: string;
  title: string;
  status: string;
  progress: number;
  downloaded_bytes: number;
  total_bytes: number;
  speed_mb_s: number;
  current_file: string;
  error: string;
}

export interface GalleryItem {
  id: string;
  filename: string;
  folder: string;
  media_type: "image" | "video";
  url: string;
  thumb_url: string;
  width?: number;
  height?: number;
  size_bytes?: number;
  created_at?: number;
}

export interface PromptLogEntry {
  id?: number;
  node_id?: string;
  timestamp?: number;
  model?: string;
  estimated_context_tokens?: number;
  immutable_prefix_tokens?: number;
  history_turns_included?: number;
  history_turns_total?: number;
  summarized_count?: number;
  completion_params?: Record<string, any>;
  history_optimization?: {
    enabled: boolean;
    optimized_turns: number;
    raw_history_tokens: number;
    optimized_history_tokens: number;
    saved_tokens: number;
    kept_latest_full: boolean;
  };
  auto_dice_roll?: Record<string, any> | null;
  triggered_worldbooks?: Array<{ name?: string; [key: string]: any }>;
  applied_regex?: Array<any>;
  assembled_messages?: Array<{ role: string; content: string }>;
}
