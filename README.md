# research-outreach-agent

A semi-automated research opportunity scout for discovering public research contacts, ranking relevance, and producing personalized contact recommendations for manual outreach.

It does not send emails, scrape LinkedIn, bypass login walls, or pretend to contact anyone for you. It collects public information, keeps source URLs, and exports Google Sheets-ready CSV files suitable for manual evaluation and personalization.

## Install

```bash
python3.11 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
```

## Environment

```bash
cp .env.example .env
```

Add keys only if you want optional API-backed features:

- `SERPAPI_API_KEY` for SerpAPI search
- `TAVILY_API_KEY` for Tavily search

Without search keys, use `--search-provider none`; the tool crawls relevant internal links from each `seed_url`.

## Prepare Targets

Edit `data/targets.csv` with:

- `target_name`
- `target_type`
- `country`
- `field`
- `priority`
- `notes`
- `seed_url`

Use public lab, people, team, research, project, or contact URLs where possible.

## Run

Fallback crawl mode:

```bash
python -m src.main --input data/targets.csv --output data/research_opportunities.csv --max-leads-per-target 20 --search-provider none
```

With SerpAPI:

```bash
python -m src.main --input data/targets.csv --output data/research_opportunities.csv --search-provider serpapi --max-leads-per-target 20
```

Useful options:

- `--min-score 60`
- `--crawl-depth 1`
- `--max-pages-per-target 20`
- `--delay 2`

## Scoring and Personalization

The tool ranks contacts by relevance and produces a personalization hook, research topics, and suggested contribution areas for manual outreach.

## Attachment Support

By default, generated emails mention near the end that you attached:

- your CV/resume
- a CERN recommendation letter

English sentence:

```text
I have attached my CV and a recommendation letter from CERN.
```

German sentence:

```text
Meinen Lebenslauf sowie ein Empfehlungsschreiben vom CERN habe ich beigefügt.
```

To disable attachment mentions, edit `src/config.py`:

```python
has_cv: bool = False
has_cern_recommendation: bool = False
```

You can also customize `attachments_note_en` and `attachments_note_de` there.

## Outputs

The main output is `data/research_opportunities.csv` with:

- researcher name, position, organization, country
- contact email and profile URL
- research topics
- why the contact is relevant
- suggested contribution areas
- personalization hook
- priority score and tier

Intermediate files are saved after each target:

- `data/leads_raw.csv`
- `data/leads_scored.csv`

## Manual Review Workflow

1. Open `data/research_opportunities.csv` in a spreadsheet.
2. Check every `source_url` and `profile_url`.
3. Verify the person, role, email, and personalization hook.
4. Use the scout output to craft a short manual outreach message or follow-up.
5. Contact only the most promising, relevant opportunities.

The generated text is a starting point, not a claim that the person is a fit.

## Customizing Your Profile

Edit `src/config.py`, especially `MyContext`, to change your background, visit dates, interests, contribution areas, attachment notes, German-country language selection, and outreach tone.

## Ethics And Limits

This project is intentionally conservative:

- no automatic email sending
- no LinkedIn scraping
- no login-wall bypassing
- no fake personalization
- public URLs are saved for review
- delays are added between requests
- extraction errors are skipped instead of crashing a whole run
