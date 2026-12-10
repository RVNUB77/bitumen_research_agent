from __future__ import annotations

import json
from pathlib import Path

ROOT_DIR = Path(__file__).resolve().parents[1]
TOKENS_PATH = Path(__file__).resolve().parent / "tokens.json"
TOKENS_CSS_PATH = ROOT_DIR / "static" / "tokens.css"


def load_tokens() -> dict:
    return json.loads(TOKENS_PATH.read_text(encoding="utf-8"))


def build_tokens_css(tokens: dict | None = None, font_url_prefix: str = "/static/fonts") -> str:
    t = tokens or load_tokens()
    c = t["colors"]
    ty = t["typography"]
    sp = t["spacePx"]
    ra = t["radiusPx"]
    mo = t["motion"]
    sh = t["shadow"]
    pg = t["page"]

    font_faces = f"""@font-face {{
  font-family: 'Bricolage Grotesque';
  font-style: normal;
  font-weight: 600;
  font-display: swap;
  src: url('{font_url_prefix}/bricolage-grotesque-600-latin-ext.woff2') format('woff2');
  unicode-range: U+0100-02BA, U+02BD-02C5, U+02C7-02CC, U+02CE-02D7, U+02DD-02FF, U+0304, U+0308, U+0329, U+1D00-1DBF, U+1E00-1E9F, U+1EF2-1EFF, U+2020, U+20A0-20AB, U+20AD-20C4, U+2113, U+2C60-2C7F, U+A720-A7FF;
}}
@font-face {{
  font-family: 'Bricolage Grotesque';
  font-style: normal;
  font-weight: 600;
  font-display: swap;
  src: url('{font_url_prefix}/bricolage-grotesque-600-latin.woff2') format('woff2');
  unicode-range: U+0000-00FF, U+0131, U+0152-0153, U+02BB-02BC, U+02C6, U+02DA, U+02DC, U+0304, U+0308, U+0329, U+2000-206F, U+20AC, U+2122, U+2191, U+2193, U+2212, U+2215, U+FEFF, U+FFFD;
}}
@font-face {{
  font-family: 'Bricolage Grotesque';
  font-style: normal;
  font-weight: 700;
  font-display: swap;
  src: url('{font_url_prefix}/bricolage-grotesque-700-latin-ext.woff2') format('woff2');
  unicode-range: U+0100-02BA, U+02BD-02C5, U+02C7-02CC, U+02CE-02D7, U+02DD-02FF, U+0304, U+0308, U+0329, U+1D00-1DBF, U+1E00-1E9F, U+1EF2-1EFF, U+2020, U+20A0-20AB, U+20AD-20C4, U+2113, U+2C60-2C7F, U+A720-A7FF;
}}
@font-face {{
  font-family: 'Bricolage Grotesque';
  font-style: normal;
  font-weight: 700;
  font-display: swap;
  src: url('{font_url_prefix}/bricolage-grotesque-700-latin.woff2') format('woff2');
  unicode-range: U+0000-00FF, U+0131, U+0152-0153, U+02BB-02BC, U+02C6, U+02DA, U+02DC, U+0304, U+0308, U+0329, U+2000-206F, U+20AC, U+2122, U+2191, U+2193, U+2212, U+2215, U+FEFF, U+FFFD;
}}
@font-face {{
  font-family: 'IBM Plex Sans';
  font-style: normal;
  font-weight: 400;
  font-display: swap;
  src: url('{font_url_prefix}/ibm-plex-sans-400-latin-ext.woff2') format('woff2');
  unicode-range: U+0100-02BA, U+02BD-02C5, U+02C7-02CC, U+02CE-02D7, U+02DD-02FF, U+0304, U+0308, U+0329, U+1D00-1DBF, U+1E00-1E9F, U+1EF2-1EFF, U+2020, U+20A0-20AB, U+20AD-20C4, U+2113, U+2C60-2C7F, U+A720-A7FF;
}}
@font-face {{
  font-family: 'IBM Plex Sans';
  font-style: normal;
  font-weight: 400;
  font-display: swap;
  src: url('{font_url_prefix}/ibm-plex-sans-400-latin.woff2') format('woff2');
  unicode-range: U+0000-00FF, U+0131, U+0152-0153, U+02BB-02BC, U+02C6, U+02DA, U+02DC, U+0304, U+0308, U+0329, U+2000-206F, U+20AC, U+2122, U+2191, U+2193, U+2212, U+2215, U+FEFF, U+FFFD;
}}
@font-face {{
  font-family: 'IBM Plex Sans';
  font-style: normal;
  font-weight: 500;
  font-display: swap;
  src: url('{font_url_prefix}/ibm-plex-sans-500-latin-ext.woff2') format('woff2');
  unicode-range: U+0100-02BA, U+02BD-02C5, U+02C7-02CC, U+02CE-02D7, U+02DD-02FF, U+0304, U+0308, U+0329, U+1D00-1DBF, U+1E00-1E9F, U+1EF2-1EFF, U+2020, U+20A0-20AB, U+20AD-20C4, U+2113, U+2C60-2C7F, U+A720-A7FF;
}}
@font-face {{
  font-family: 'IBM Plex Sans';
  font-style: normal;
  font-weight: 500;
  font-display: swap;
  src: url('{font_url_prefix}/ibm-plex-sans-500-latin.woff2') format('woff2');
  unicode-range: U+0000-00FF, U+0131, U+0152-0153, U+02BB-02BC, U+02C6, U+02DA, U+02DC, U+0304, U+0308, U+0329, U+2000-206F, U+20AC, U+2122, U+2191, U+2193, U+2212, U+2215, U+FEFF, U+FFFD;
}}
@font-face {{
  font-family: 'IBM Plex Sans';
  font-style: normal;
  font-weight: 600;
  font-display: swap;
  src: url('{font_url_prefix}/ibm-plex-sans-600-latin-ext.woff2') format('woff2');
  unicode-range: U+0100-02BA, U+02BD-02C5, U+02C7-02CC, U+02CE-02D7, U+02DD-02FF, U+0304, U+0308, U+0329, U+1D00-1DBF, U+1E00-1E9F, U+1EF2-1EFF, U+2020, U+20A0-20AB, U+20AD-20C4, U+2113, U+2C60-2C7F, U+A720-A7FF;
}}
@font-face {{
  font-family: 'IBM Plex Sans';
  font-style: normal;
  font-weight: 600;
  font-display: swap;
  src: url('{font_url_prefix}/ibm-plex-sans-600-latin.woff2') format('woff2');
  unicode-range: U+0000-00FF, U+0131, U+0152-0153, U+02BB-02BC, U+02C6, U+02DA, U+02DC, U+0304, U+0308, U+0329, U+2000-206F, U+20AC, U+2122, U+2191, U+2193, U+2212, U+2215, U+FEFF, U+FFFD;
}}"""

    vars_css = f"""
:root {{
  --canvas: {c['canvas']};
  --surface: {c['surface']};
  --ink: {c['ink']};
  --ink-muted: {c['ink-muted']};
  --line: {c['line']};
  --control: {c['control']};
  --accent: {c['accent']};
  --on-accent: {c['on-accent']};
  --inverse: {c['inverse']};
  --on-inverse: {c['on-inverse']};
  --inverse-raised: {c['inverse-raised']};

  --font-display: {ty['display']};
  --font-body: {ty['body']};
  --text-sm: {ty['scalePx']['sm']}px;
  --text-base: {ty['scalePx']['base']}px;
  --text-md: {ty['scalePx']['md']}px;
  --text-lg: {ty['scalePx']['lg']}px;
  --text-xl: {ty['scalePx']['xl']}px;
  --body-lh: {ty['bodyLineHeight']};
  --measure: {ty['measureCh']}ch;

  --print-body: {ty['print']['bodyPt']}pt;
  --print-lh: {ty['print']['bodyLineHeight']};
  --print-h1: {ty['print']['h1Pt']}pt;
  --print-label: {ty['print']['labelPt']}pt;
  --print-hero: {ty['print']['heroStatPt']}pt;

  --space-1: {sp['1']}px;
  --space-2: {sp['2']}px;
  --space-3: {sp['3']}px;
  --space-4: {sp['4']}px;
  --space-6: {sp['6']}px;
  --space-8: {sp['8']}px;
  --space-12: {sp['12']}px;
  --space-18: {sp['18']}px;

  --radius-control: {ra['control']}px;
  --radius-panel: {ra['panel']}px;

  --motion-duration: {mo['durationMs']}ms;
  --motion-ease: {mo['easing']};
  --shadow-float: {sh['float']};

  --page-margin-x: {pg['marginSideMm']}mm;
  --page-margin-y: {pg['marginVerticalMm']}mm;
}}
"""
    return font_faces + "\n" + vars_css.strip() + "\n"


def write_tokens_css() -> Path:
    TOKENS_CSS_PATH.parent.mkdir(parents=True, exist_ok=True)
    TOKENS_CSS_PATH.write_text(build_tokens_css(), encoding="utf-8")
    return TOKENS_CSS_PATH


if __name__ == "__main__":
    write_tokens_css()
    print("Generated", TOKENS_CSS_PATH)
