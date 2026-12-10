# Security

## Controls

| Threat | Control | Tested by |
|---|---|---|
| Password theft from DB | scrypt (N=2^14, r=8, p=1), per-password salt, constant-time compare | `test_security`, `test_auth` |
| User enumeration by timing | dummy hash verification for unknown e-mails; identical error text | `test_auth` |
| Token forgery / tampering | HMAC-SHA256 over a fixed-format payload; single algorithm, no `alg` header | `test_security` |
| Stolen session | 8-hour expiry, logout revocation (`jti`), "sign out everywhere" and password change bump `token_version` | `test_auth`, `test_api_security` |
| Missing secret in production | startup fails without a 32+ character `RESOLVEAI_SECRET_KEY` | `test_security` |
| Privilege escalation | permission per route; investigators limited to owned/assigned cases; admins cannot demote or disable themselves | `test_auth`, `test_api_security` |
| Case ID probing | inaccessible cases return 404 | `test_api_security` |
| Brute force | 10 sign-ins/min per IP+e-mail, 5 registrations/10 min per IP, 30 uploads/min per user, global per-IP limit | `test_security`, `test_api_security` |
| Malicious uploads | extension allow-list, magic-byte check, NUL check for text, 10 MB cap read without unbounded buffering, 50-page PDF cap, files served as attachments with `nosniff` | `test_evidence_intel`, `test_api_security` |
| XSS / clickjacking | CSP (`script-src 'self'`, `frame-ancestors 'none'`), X-Frame-Options, React escaping | `test_api_security` |
| Client flagging real evidence as simulated | server forces `simulated=false` on real evidence | `test_api_security` |
| Forged webhooks / replay | HMAC over timestamp + body, 5-minute window, type allow-list, 64 KB limit | `test_security`, `test_platform` |
| Live payment keys in a demo | sandbox adapters refuse `sk_live_` / `rzp_live_` keys | `test_platform` |
| Undetected record edits | hash-chained audit covering results, simulations and file hashes | `test_api`, `test_platform` |

Security-relevant events (sign-ins, failures, lockouts, role changes) go to `security_events`, visible to admins.

## Out of scope / known gaps

* Rate limits are in-process; multiple instances need a shared store (Redis).
* Tokens are bearer tokens in `sessionStorage`: an XSS bug would expose them. The CSP reduces but does not remove this risk.
  An HttpOnly-cookie session with CSRF protection is the stronger option for a public deployment.
* No MFA, password reset e-mail, or account lockout beyond rate limiting.
* The audit chain is tamper-evident, not tamper-proof: someone with write access to the database can rewrite it consistently.
* Uploaded files are not malware-scanned.
* No external penetration test has been performed.

Report vulnerabilities privately to the maintainers rather than in a public issue.
