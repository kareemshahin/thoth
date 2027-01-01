# Set up thoth for your team

You need your docs as a folder of Markdown files, and [uv](https://docs.astral.sh/uv/getting-started/installation/), Docker, and [Ollama](https://ollama.com/) on your machine. There's no code to change.

**One limit first:** thoth has no login yet, so run it on your own machine and don't open it to a network.

## 1. Choose your settings

```bash
cp .env.example .env
```

Then set any of these in `.env`. All of them are optional.

| Setting | What it does |
|---|---|
| `THOTH_BOT_NAME` | The name people see in the chat window. API clients still ask for the model `thoth`. |
| `THOTH_INSTRUCTIONS_FILE` | A Markdown file with your team's instructions (see below). The path is absolute, or starts from this folder with `./` or `../`. |
| `THOTH_DOCS_URL` | Where your docs are published, to make the sources clickable. thoth adds each page's path to it, such as `/deploys/rollbacks.md`. That suits GitHub and GitLab. If your site's addresses don't end in `.md`, leave this out, or the links won't work. |
| `THOTH_SEARCH_LIMIT` | How many chunks of your docs the model gets for each question. The default is 10. More can find more, but it's slower and has to fit in the model's memory (`num_ctx` in [litellm/config.yaml](../litellm/config.yaml)). |

### Your team's instructions

Use this file for tone and for what to do when the docs aren't enough. For example:

```markdown
- You help engineers at Acme, who know Kubernetes well. Don't explain the basics.
- If something in production is broken right now, tell them to page the platform on-call first.
- If the docs don't cover a question, suggest asking in #platform-help.
```

Keep it short, because small models lose track of long lists. Facts belong in your docs, where thoth can cite them. This file adds to thoth's own rules, such as answering only from the docs and citing sources. It doesn't replace them.

## 2. Start it and load your docs

```bash
make install
make models
make up
make ingest DOCS=path/to/your/docs
```

Open [http://localhost:3000](http://localhost:3000) and ask something your docs answer.

## 3. Keep it up to date

| After you change | Run |
|---|---|
| Your docs | `make ingest DOCS=path/to/your/docs` |
| `.env` | `make up` |
| The instructions file | `make down && make up`, because `make up` alone doesn't notice changes inside it |

To see whether a change helped, write down some questions your team really asks, with the facts a right answer needs. Use the [sample questions](../examples/platform-engineering/questions.toml) as a template, and run `make eval QUESTIONS=path/to/questions.toml`.

Keep the text before a page's first `##` heading short. thoth repeats it in every chunk of that page, so a long one makes all of them harder to find.

thoth treats every page as true, so delete or update old ones. If an answer looks wrong, [check the search](../README.md#checking-search) first.
