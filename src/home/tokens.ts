export interface ThemeTokens {
  paper: string;
  surface: string;
  minor: string;
  major: string;
  ink: string;
  mute: string;
  acc: string;
}

export function readThemeTokens(): ThemeTokens {
  const cs = getComputedStyle(document.documentElement);
  const get = (name: string, fallback: string) => cs.getPropertyValue(name).trim() || fallback;
  return {
    paper: get('--paper', '#F4F2EA'),
    surface: get('--surface', '#ECE9DF'),
    minor: get('--minor', '#E7E4D9'),
    major: get('--major', '#D3CFC0'),
    ink: get('--ink', '#141414'),
    mute: get('--mute', '#5E5C55'),
    acc: get('--acc', '#1F3BD1'),
  };
}

export function onThemeTokensChange(cb: (tokens: ThemeTokens) => void): () => void {
  const handler = () => cb(readThemeTokens());
  window.addEventListener('matis:theme-change', handler);
  const mq = window.matchMedia('(prefers-color-scheme: dark)');
  mq.addEventListener('change', handler);
  return () => {
    window.removeEventListener('matis:theme-change', handler);
    mq.removeEventListener('change', handler);
  };
}
