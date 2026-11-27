"""Public legal, consent, and domain-verification routes served from the app origin."""

import re

from fastapi import APIRouter, HTTPException
from fastapi.responses import HTMLResponse, PlainTextResponse

from app.config import settings

router = APIRouter(tags=["legal"])

_META_CONTENT_RE = re.compile(r'content=["\']([a-zA-Z0-9_-]+)["\']')
_STATIC_SITE_VERIFICATION_TOKENS = frozenset(
    {
        "0646ce9fd1b84e8e",
        "d13b0fb0fda0b2f7",
    }
)


def normalize_site_verification_token(raw: str) -> str:
    """Normalize Search Console HTML tag/filename/token into the bare verification token."""
    cleaned = raw.strip()
    if not cleaned:
        return ""
    meta_match = _META_CONTENT_RE.search(cleaned)
    if meta_match:
        return meta_match.group(1)
    if cleaned.startswith("google") and cleaned.endswith(".html"):
        return cleaned.removeprefix("google").removesuffix(".html")
    return cleaned


@router.get("/google{token}.html", response_class=PlainTextResponse, include_in_schema=False)
async def google_site_verification_file(token: str) -> PlainTextResponse:
    """Serve the Google Search Console HTML verification file when configured."""
    allowed = {
        candidate
        for candidate in (
            *_STATIC_SITE_VERIFICATION_TOKENS,
            normalize_site_verification_token(settings.google_site_verification),
        )
        if candidate
    }
    if token not in allowed:
        raise HTTPException(404, "not found")
    return PlainTextResponse(f"google-site-verification: google{token}.html")


_PAGE_STYLE = """
  body {
    margin: 0;
    background: #0c0d0f;
    color: #f3f1ec;
    font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, sans-serif;
    line-height: 1.65;
  }
  main {
    max-width: 720px;
    margin: 0 auto;
    padding: 48px 20px 64px;
  }
  .eyebrow {
    font-size: 12px;
    letter-spacing: 0.14em;
    text-transform: uppercase;
    color: #e2a84b;
    margin: 0 0 10px;
  }
  h1 {
    font-size: 32px;
    line-height: 1.2;
    margin: 0 0 20px;
  }
  h2 {
    font-size: 18px;
    margin: 28px 0 8px;
    color: #ffffff;
  }
  p, li {
    color: #c8c5bd;
    font-size: 15px;
  }
  a {
    color: #e2a84b;
  }
  .nav {
    margin-top: 36px;
    padding-top: 20px;
    border-top: 1px solid #262930;
    font-size: 14px;
  }
"""


@router.get("/privacy", response_class=HTMLResponse, include_in_schema=False)
async def privacy_policy() -> HTMLResponse:
    html = f"""<!doctype html>
<html lang="en">
<head>
  <meta charset="utf-8" />
  <meta name="viewport" content="width=device-width, initial-scale=1" />
  <title>Privacy Policy — LensCraft</title>
  <style>{_PAGE_STYLE}</style>
</head>
<body>
  <main>
    <p class="eyebrow">LensCraft</p>
    <h1>Privacy Policy</h1>
    <p>Effective date: November 28, 2026</p>
    <p>
      LensCraft is an autonomous photography Companion built for hobbyists and prepared for
      LaunchPad Hacks. This policy explains what information the app handles when
      you use the web desk or Android client.
    </p>

    <h2>1. Information We Collect</h2>
    <ul>
      <li>
        <strong>Google Account Identity:</strong> When you sign in with Google, LensCraft
        receives your basic profile (account identifier, email address, display name, and avatar
        URL) solely to maintain your photography workspace.
      </li>
      <li>
        <strong>Optional Google Drive Access (<code>drive.file</code>):</strong> Only if you
        explicitly connect Google Drive or choose files via Google Picker, LensCraft accesses only
        the files you select or reviewed outputs written into your <code>LensCraft</code> folder.
      </li>
      <li>
        <strong>Uploaded Shots &amp; Camera Media:</strong> Still images you upload or approve via
        Android Phone Source are stored on configured application storage to compute EXIF/pixel
        measurements, visual Evidence overlays, Shoot Records, Experiments, and downloadable
        Deconstruction stories.
      </li>
    </ul>

    <h2>2. AI &amp; Model Processing</h2>
    <p>
      LensCraft processes your selected Shots with Google Gemini, Firebase AI Logic (on-device
      Gemini Nano when supported, falling back to cloud Gemini protected by Firebase App Check), and
      configured backup inference endpoints (including Groq Cloud if enabled on the host server) to
      produce structured photography readings. LensCraft does not sell your images, share your data
      with advertisers, or use Google Workspace user data to train third-party general-purpose AI
      models.
    </p>

    <h2>3. Google API Services User Data Policy</h2>
    <p>
      LensCraft's use and transfer of information received from Google APIs adheres to the Google
      API Services User Data Policy, including the Limited Use requirements. OAuth permissions stay
      strictly scoped to basic identity (<code>openid</code>, <code>email</code>,
      <code>profile</code>) and optional per-file Google Drive access (<code>drive.file</code>) for
      explicitly selected photography media and reviewed outputs.
    </p>

    <h2>4. Data Retention &amp; Deletion</h2>
    <p>
      You stay in control of your records. Signing out ends your session, disconnecting Google Drive
      revokes stored refresh tokens without deleting your Drive files, and deleting your account
      (via Settings on Android or <code>DELETE /api/account</code>) permanently removes your
      LensCraft profile, Shots, Runs, and stored media.
    </p>

    <h2>5. Contact</h2>
    <p>
      Questions about this policy or data deletion requests can be directed to
      <code>nishantma05@gmail.com</code>.
    </p>

    <div class="nav">
      <a href="/login">Back to LensCraft</a> &middot; <a href="/terms">Terms of Service</a>
    </div>
  </main>
</body>
</html>"""
    return HTMLResponse(content=html)


@router.get("/terms", response_class=HTMLResponse, include_in_schema=False)
async def terms_of_service() -> HTMLResponse:
    html = f"""<!doctype html>
<html lang="en">
<head>
  <meta charset="utf-8" />
  <meta name="viewport" content="width=device-width, initial-scale=1" />
  <title>Terms of Service — LensCraft</title>
  <style>{_PAGE_STYLE}</style>
</head>
<body>
  <main>
    <p class="eyebrow">LensCraft</p>
    <h1>Terms of Service</h1>
    <p>Effective date: November 28, 2026</p>
    <p>
      By using LensCraft, you retain full copyright and ownership over every Shot you upload,
      capture, keep, or export.
    </p>
    <h2>1. Permitted Use</h2>
    <p>
      Upload only photography media you own or have permission to analyze. Do not upload unlawful or
      abusive content or attempt automated quota exhaustion against public demo endpoints.
    </p>
    <h2>2. Service Notice</h2>
    <p>
      LensCraft is provided as-is as an active LaunchPad Hacks engineering preview.
      Model interpretations are structured photography aids, not factual guarantees or
      artistic grades.
    </p>
    <div class="nav">
      <a href="/login">Back to LensCraft</a> &middot; <a href="/privacy">Privacy Policy</a>
    </div>
  </main>
</body>
</html>"""
    return HTMLResponse(content=html)
