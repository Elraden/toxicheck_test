import { ref } from 'vue';
const key = 'toxiccheck.tutorial';
type Tip = 'scan' | 'catalog' | 'preferences' | 'history';
let initial: { enabled?: boolean; seen?: Tip[] } = {};
try { const value = JSON.parse(localStorage.getItem(key) ?? '{}'); if (value && typeof value === 'object') initial = value; } catch { /* storage unavailable */ }
export const tipsEnabled = ref(initial.enabled !== false);
export const seenTips = ref<Tip[]>(Array.isArray(initial.seen) ? initial.seen.filter(x => ['scan','catalog','preferences','history'].includes(x)) : []);
function persist() { try { localStorage.setItem(key, JSON.stringify({ enabled: tipsEnabled.value, seen: seenTips.value })); } catch { /* retain in memory */ } }
export function setTipsEnabled(value: boolean) { tipsEnabled.value = value; persist(); }
export function dismissTip(tip: Tip) { if (!seenTips.value.includes(tip)) seenTips.value = [...seenTips.value, tip]; persist(); }
