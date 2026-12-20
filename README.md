# Account Deletions

A machine-readable directory of **how to delete your account** on 2,700+ sites, made for tools that find
your old accounts (holehe, ignorant, Maigret, WhatsMyName) and then need to tell you how to close them.

It's built on [JustDeleteMe](https://github.com/jdm-contrib/jdm) and adds what a tool needs on top:

- **One normalized JSON file** (`dist/accounts.json`) with stable ids and clean, lowercase domains.
- **Aliases** for the domains scanners actually report (`protonmail.ch`, `office365.com`) that JustDeleteMe
  files under another name.
- **Privacy contacts** (`privacy_email`) for sites with no delete button, so a tool can address a legal
  deletion request (PIPEDA, Quebec Law 25, GDPR, CCPA) to the right place.
- **Weekly link checks.** Every deletion URL is fetched each week; a link is only reported broken after it
  fails twice in a row. Results land in `status/links.json` and in each record's `link` field.
- **A weekly pull request** that syncs JustDeleteMe, rebuilds, re-checks links and lists what broke.

[Exposure Watch](https://github.com/ClamPowder/Exposure-Watch) uses it for its Deletions tab.

## Using the data

```python
from lookup import Catalog          # lookup.py has no dependencies; copy it into your project

cat = Catalog.load("dist/accounts.json")
site = cat.match("https://accounts.snapchat.com/accounts/login")
site["url"], site["difficulty"]     # ('https://accounts.snapchat.com/...', 'easy')
cat.match("protonmail.ch")["name"]  # 'Proton'
cat.match(None, name="GitHub")      # name fallback for username-search results
```

Lookup takes the **longest matching domain suffix**, so `console.aws.amazon.com` finds *Amazon AWS* before
*Amazon*, and it never matches a bare TLD.

### Record fields

| Field | Meaning |
|---|---|
| `id` | Stable slug of the name (`microsoft-account`) |
| `name` | Display name |
| `domains` | Domains the account lives on, lowercase, no scheme or `www.` |
| `url` | The deletion page, or the help page explaining deletion |
| `difficulty` | `easy` (a button), `medium` (extra steps), `hard` (contact support), `limited` (only where privacy law forces it), `impossible` |
| `notes` | Steps or consequences, Markdown links allowed |
| `email`, `email_subject`, `email_body` | Where and how to send a deletion email, when that's the method |
| `privacy_email` | Privacy officer / DPO address for legal requests (local addition) |
| `link` | `{status: ok \| blocked \| dead \| error, checked, final_url?}` from the last link check |
| `source` | `jdm`, `local`, or `jdm+local` (JustDeleteMe entry with local changes) |

`blocked` means the site refused a script (401/403/429, bot wall). The page is probably fine; don't hide it.

Full schema: `schema/accounts.schema.json`.

## Contributing

- **Corrections to an existing JustDeleteMe entry** (wrong URL, changed process): send them upstream to
  JustDeleteMe so everyone benefits; the weekly sync brings them in. If it's urgent, override it here too.
- **Everything else** goes in `overrides.yaml`:
  - `aliases:` a domain a scanner reports → an existing site id.
  - `sites:` new sites, or extra fields (`privacy_email`) on existing ones. Every entry needs
    `verified: YYYY-MM-DD`: the day you checked it by hand. Don't add a URL or address you haven't
    checked.

Then:

```bash
pip install -r requirements.txt
python build.py && python validate.py && pytest -q
```

Commit `dist/accounts.json` with your change; CI fails if it's out of date.

### Scripts

| Script | What it does |
|---|---|
| `build.py` | `upstream/` + `overrides.yaml` + `status/links.json` → `dist/accounts.json` |
| `validate.py` | Schema and sanity checks; duplicate domains across sites are warnings |
| `check_links.py` | Fetches deletion URLs (`--only id …`, `--limit N`), updates `status/links.json`, writes `status/broken.md` |
| `sync_upstream.py` | Copies `_data/sites.json` from a local JustDeleteMe clone and records the commit |

## Licence

MIT. The site data comes from JustDeleteMe (MIT, © Robb Lewis, the JDM Contrib Team and contributors); see
`LICENSE`.
