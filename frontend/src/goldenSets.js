export const goldenSets = [
  { label: 'V1 · Original policy benchmark (400)', path: 'docs/goldenset/golden_set_official_policy_400.jsonl' },
  { label: 'V2 · Revised answer key (400)', path: 'docs/goldenset/golden_set_official_policy_400_v2.jsonl' },
  { label: 'Earlier benchmark (126)', path: 'docs/goldenset/golden_set.jsonl' },
];

export function goldenPreset(path) {
  const normalized = path.replaceAll('\\', '/').replace(/^\.\//, '');
  return goldenSets.find(item => item.path === normalized);
}
