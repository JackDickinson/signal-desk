# Signal Desk

A deliberately quiet, mobile-first reader for AI models, software tooling, research,
infrastructure and Shopify development. It has no ads, analytics, accounts, API keys
or browser dependencies. Saves, read status and appearance preferences are local
to your browser and do not sync between devices.

## Run and test
```sh
python3 -m unittest discover -s tests -v
python3 -m http.server 8000 --directory site
```
Open http://localhost:8000. The first edition is bundled. To check sources and generate
an updated edition, run `python3 scripts/update.py`.

## GitHub Pages
Create a dedicated public repository with default branch `main`, push this folder,
then choose **Settings → Pages → Build and deployment → GitHub Actions**. Run
**Refresh and publish Signal Desk** from the Actions tab once to verify publication.
The workflow checks feeds at 05:23 Europe/London, retains a bounded rolling index,
and rebuilds Pages without another person or server. GitHub can delay scheduled runs,
and can disable public-repo schedules after 60 days of repository inactivity.
The workflow commits fresh data when sources respond and preserves the last deployed
edition if all fail. The UI shows freshness and source outages; an outage is not
presented as “nothing happened.” Do not commit any personal data into this repo.

## Editorial and reading policy
`scripts/sources.json` configures the allowlisted sources. The collector ranks first-party
releases and important changes above community chatter, cuts low-signal keywords,
normalises links and caps the Brief by topic. Hacker News is an attention signal,
not verification. Not every release will make the Brief or appear in a monitored feed.
`scripts/editorial.json` contains original notes and the direct reference links.
Only reviewed stories with an original write-up enter the Brief. The wider index
includes source links and marks anything still awaiting review or not verified.
A daily editorial pass adds substantive notes about scope, rollout, caveats and impact.
Do not put complete articles into the public feed unless the publisher explicitly permits
redistribution. Licensed entries may use fullText, license and licenseUrl in the
editorial file, with attribution in the text. The reader can also style text pasted
locally without uploading it or storing it when the reader closes.
