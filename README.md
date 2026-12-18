# Paperwatch — academic publication tracker

A private-by-convention reading workflow with a **public static website**. Paperwatch follows researchers and keyword queries, gathers their new papers and preprints, stores a rolling publication history, and publishes a searchable dashboard plus an RSS 2.0 feed on GitHub Pages.

No paid hosting, database server, Node build, or Python dependencies are required. For the default Europe PMC queries, no API key is necessary. The optional OpenAlex integration requires a free API key stored in GitHub Actions secrets.

## Quick start: GitHub Pages

### 1. Create the repository

Extract the ZIP first. Create a new **public** repository at [github.com/new](https://github.com/new), for example `paperwatch`. Leave README, license and .gitignore unchecked so the new repository is empty. The default branch must be named **main**.

From a terminal in the extracted directory containing this README:

```bash
git init -b main
git add -A
git commit -m "Set up Paperwatch"
git remote add origin https://github.com/YOUR-USERNAME/paperwatch.git
git push -u origin main
```

Replace `YOUR-USERNAME` and repository name with your own. If Git needs your name/email or authentication, follow the prompts for your Git installation. GitHub Desktop is also suitable: add the extracted local repository and publish it.

**Prefer the Git method:** the hidden `.github/workflows/update-papers.yml` file is essential. If you upload through GitHub's web UI instead, upload the extracted repository files and folders at the repository root (not the ZIP or a surrounding folder). Verify that `.github/workflows/update-papers.yml` exists in the repository; if it is missing, create it using GitHub's Add file → Create new file and paste the included YAML into it.

### 2. Enable GitHub Pages

1. Open your repository's **Settings → Pages**.
2. Under **Build and deployment → Source**, choose **GitHub Actions**. Do not select "Deploy from a branch" or add a second deployment workflow.
3. In **Settings → Actions → General**, ensure GitHub Actions is enabled. The included workflow explicitly requests permission to commit refreshed data; organization or branch policies must allow the workflow to push to `main`. If your repository's policy prevents this, adjust the policy if permitted, or use a personal public repository.
4. Open the **Actions** tab, select **Update papers and publish**, then **Run workflow → main → Run workflow**. An initial automatic run started before enabling Pages may have failed; this manual run is the intended first sync.

After it finishes, return to **Settings → Pages → Visit site**, or open:

```text
https://YOUR-USERNAME.github.io/paperwatch/
```

The RSS URL is:

```text
https://YOUR-USERNAME.github.io/paperwatch/feed.xml
```

Add that URL to Feedly, Inoreader, NetNewsWire, Thunderbird or any comparable RSS reader.

The workflow runs every six hours (23 minutes past 00:00, 06:00, 12:00 and 18:00 UTC), at relevant pushes to `main`, and whenever you manually run it. GitHub schedules are best-effort, not exact. Public-repository schedules may be disabled after 60 days with no repository activity; re-enable the workflow if needed.

**Privacy:** GitHub Pages and the repository are public with this setup. Your watchlist, queries, and collected publication metadata will be public. Browser read/unread and saved statuses are stored locally, not committed or synced. Never add private notes, credentials or sensitive data to the repo. For a private research watchlist, use the local version or an access-controlled hosting option instead.

## What is included?

- Latest publications and separately labelled preprints, as indexed by the configured sources.
- Six starter researcher searches in transcription, RNA stability and decay, and five keyword queries related to bacterial gene regulation.
- Author, research-group navigation, topic, preprint, published-date, author-position, text search, and read/saved filters.
- Sorting by publication date, discovery date or title.
- Expandable short abstract excerpts and links to the original records.
- Browser-local bookmarks and read/unread status, plus light/dark theme.
- CSV and BibTeX exports of the currently filtered result set.
- RSS feed with stable item identifiers; RSS item dates represent discovery, while publication dates are in the dashboard and RSS descriptions.
- History stored in JSON, DOI/source-ID deduplication, and conservative suggestions for possible publication/preprint pairs sharing a normalized title and first author. Different DOIs remain separate records. Suggestions are not proof that the records are versions of the same study.
- Update warnings on the dashboard when source queries fail or hit pagination caps.

The starter watchlist is an example tailored to bacterial transcription/RNA work, not a definitive list of competing labs. It uses initials-based author searches, not verified persistent author identifiers. Review results and replace the examples with your own selected researchers.

## Edit the watchlist

Edit **`watchlist.json`** at the repository root (on GitHub: open the file, click the pencil, commit changes). You can also use the site’s Manage watchlist dialog to view the config and open the GitHub editor after deployment. The dialog downloads a JSON copy; GitHub is the source of truth.

### Add a researcher

Append an entry to the `authors` list, separated by a comma. Use a unique lowercase slug for `id`.

```json
{
  "id": "another-researcher",
  "name": "Example Researcher",
  "group": "My research group",
  "surname": "Researcher",
  "initials": "E",
  "europe_pmc_query": "AUTH:\"Researcher E\"",
  "orcid": "",
  "openalex_id": ""
}
```

This example is fictional. The `AUTH` syntax matches surname and initials, which is useful but can return namesakes. Add middle initials if appropriate, or use a verified ORCID. With ORCID populated, Europe PMC queries use `AUTHORID:"..."` instead of the name query. ORCID matching is precise but may miss works not linked to that identifier. Author position is computed only when identifiable in returned metadata; ambiguous or truncated authorship data may have an unknown position. Name-based author matches are clearly labelled in the UI.

### Track OpenAlex authors (optional)

1. Find the researcher at [OpenAlex](https://openalex.org/) and verify their publication list and affiliation. Copy the author ID from their profile URL (starts with `A`, followed by digits).
2. Place that ID in the author's `openalex_id` field. Use a verified actual ID, not a made-up ID. Keep the Europe PMC query/ORCID to search both sources, or set those fields to empty to search only OpenAlex.
3. Obtain an API key from [OpenAlex settings](https://openalex.org/settings/api).
4. In GitHub's repository **Settings → Secrets and variables → Actions → New repository secret**, create `OPENALEX_API_KEY` and paste the key's value there. Do not commit the key or enter it into the website.

OpenAlex is optional and used only for configured author IDs; its coverage extends beyond biomedical literature. Its API has quotas and usage-based pricing; a modest watchlist typically fits the free budget, but do not enable paid usage without reviewing your limits. Avoid overly broad queries and watch for dashboard warnings.

### Add a topic

Append an entry to the `topics` list:

```json
{
  "id": "expressome",
  "name": "Expressome structure",
  "query": "TITLE_ABS:(expressome OR \"transcription-translation coupling\") AND TITLE_ABS:(structure OR cryo-EM)"
}
```

Use Europe PMC's [Advanced search](https://europepmc.org/advancesearch) to check your query. Boolean logic, author, journal, title/abstract, and organism terms are supported. The updater appends its own date window. To radically change an existing query, use a new ID; prior records with the old ID will be removed on a successful sync if they have no other active matches.

### Configure history

At the top of `watchlist.json`:

| Field | Default | Meaning |
|---|---:|---|
| `lookback_days` | 365 | Date window searched each run, including first run |
| `retention_days` | 730 | How long collected papers are retained by publication date |
| `max_pages_per_query` | 4 | Up to 400 records per source/query per run |
| `site_title` | Paperwatch | Display name and RSS title |

A wider lookback can find late-indexed older papers, but requires more calls, and broad/capped queries may miss older results. Set `lookback_days <= retention_days`. Increase page size limit thoughtfully and narrow noisy terms. Changing frequency: edit the cron expression in `.github/workflows/update-papers.yml`.

## Run locally with Anaconda / Python

Open a terminal or Anaconda Prompt in the extracted directory:

```bash
python -m unittest discover -s tests -v
python scripts/update.py
python -m http.server 8000 --directory site
```

Then go to <http://localhost:8000>. The updater uses public APIs and requires internet access. When done, press Ctrl+C in the terminal to stop the server.

If you just want to see the layout before contacting the APIs, skip `python scripts/update.py` and click **Explore demo** on the dashboard. Demo records are entirely fictional, clearly marked, excluded from the actual feed, and browser-local reading state is separate from live paper state. CSV/BibTeX exports from demo mode are prefixed DEMO.

Optional OpenAlex key for local use: set the `OPENALEX_API_KEY` environment variable in your shell or environment manager. Do not store it in the repo.

For a locally generated RSS feed with correct site links, provide the eventual site URL:

```bash
python scripts/update.py --site-url https://YOUR-USERNAME.github.io/paperwatch/
```

## Project layout

```text
watchlist.json                      Author and topic configuration (edit this)
site/
  index.html                        Dashboard
  style.css                         Responsive light/dark design
  app.js                            Search, filtering, local reading state, exports
  data/
    papers.json                     Generated collection and update status
    watchlist.json                  Generated public config snapshot
  feed.xml                          Generated RSS
scripts/
  update.py                         Retrieve, merge and generate data
tests/
  test_update.py                    Offline tests
.github/workflows/
  update-papers.yml                 Schedule, refresh, persist, deploy
README.md
```

The deployment artifact contains only `site/`; source code and scripts remain in your repository. The workflow persists refreshed data via a commit and deploys in that same run (it does not depend on the generated commit triggering another workflow).

## Troubleshooting / limitations

| Problem | Fix |
|---|---|
| Website shows "Awaiting first sync" | Run the workflow manually; inspect the Actions logs. |
| Pages build failed or 404 | Set Pages source to GitHub Actions; verify main branch and successful Deploy step. |
| Workflow cannot push | Check repository/org policy and `main` protection; if you edited the repo during refresh, rerun the workflow after the edit finishes. |
| No OpenAlex results | Verify actual author ID and the optional key; inspect warnings. |
| Wrong author | Review the name match and configure verified ORCID and/or OpenAlex ID. |
| Missing papers | Check indexing coverage, ORCID linkage, source delays, publication date window and query page caps. |
| Local site doesn't load | Use the local HTTP server; do not double-click HTML. |
| RSS reader has no entries | Wait for initial successful sync, then use the deployed feed.xml URL. |
| Unread/bookmarks lost after changing browser/device | Reading state is browser local; it is not a cloud account and is not synchronized. |

There is no Google Scholar scraping or guarantee of exhaustive coverage. Europe PMC covers PubMed-indexed articles and numerous preprint sources, including bioRxiv, with indexing delays. OpenAlex adds broader coverage for verified configured IDs; not every arXiv record or preprint will be found. DOI matching removes most duplicate records, not all possible duplicates. Non-preprint records are labelled “Publication,” not asserted to be peer-reviewed. Abstract excerpts are shown only if provided by the index, and the original record is linked.

## Implementation validation

The archive contains offline unit tests for both sources' parsing, authorship matching, pagination, stable deduplication, preprint/published separation, XML generation, configuration, and failure recovery. The workflow runs these tests before refreshing. JavaScript syntax, HTML element bindings and YAML parsing were checked. Offline JavaScript logic checks also passed for demo records, text/type/author/topic filters, saved/unread state, and export/link safety. The live scholarly API calls and actual GitHub deployment need to be verified from your repository; this build environment's network did not permit a live Europe PMC check. The browser executable was unavailable here, so full visual and interactive browser verification was not performed.

## API and deployment references

- [Europe PMC REST API](https://europepmc.org/RestfulWebService) and [query builder](https://europepmc.org/advancesearch)
- [OpenAlex API](https://help.openalex.org/api/) and [pricing](https://help.openalex.org/access/pricing/)
- [GitHub Pages publishing source](https://docs.github.com/en/pages/getting-started-with-github-pages/configuring-a-publishing-source-for-your-github-pages-site)
- [GitHub Actions schedule event](https://docs.github.com/en/actions/reference/workflows-and-actions/events-that-trigger-workflows#schedule)

Publication records and excerpts are supplied by Europe PMC/OpenAlex, not generated by Paperwatch. Follow source links for full publication details.
