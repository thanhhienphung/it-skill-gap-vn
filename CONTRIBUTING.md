# Contributing

Thank you for your interest in this project. It is the code of a master's thesis, so the main goal is that other people can **read, rerun and check** the results.

## Ways to help

- **Report a problem:** a step that fails, a wrong number, a broken link or an unclear sentence in the guides. Open an issue with the "Problem report" template.
- **Ask a question** about the method or the data. Open an issue with the "Question" template.
- **Suggest a fix:** open a pull request (see below).

## Before you open a pull request

1. Open an issue first for large changes, so we can agree on the idea.
2. Create a branch from `main` with a short name, for example `fix/pipeline-status` or `docs/data-guide`.
3. Keep one topic per pull request.
4. Rerun what you changed:
   - `python src/pipeline.py` shows the status of every step.
   - `python <script> --help` must work for every script you touched.
   - `python -m compileall -q src` must pass.
5. Fill in the pull request template.

## Rules for the code

- Python 3.12 or later. Names of files, functions, variables, columns and keys are in English.
- Vietnamese is kept only where it is data: job posting text, matching patterns, skill aliases and the original ICAIN prompt.
- Keep the fixed settings that make the results comparable: the Qwen3-8B revision, 4-bit loading, temperature 0, the PhoBERT hyper-parameters, the random seeds and the locked test set.
- Never use the test set to tune the dictionary, the rules or the review of new skill names.

## Rules for the guides

- Clear language and short sentences. Explain new terms the first time they appear.
- Plain text: no emoji, arrow symbols, semicolons or long dashes.
- English and Vietnamese guides (`README.md` and `README.vi.md`, `docs/*.md` and `docs/*.vi.md`) must say the same thing. Update both.

## Data and privacy

- Do not commit job posting text, model weights, tokens, passwords or personal data. `.gitignore` keeps `data/` (except the data guide and the raw record index) and `models/` out of the repository.
- Remove contact details (emails, phone numbers, contact names) before you store any new posting.

## Commit messages

Use a short summary in the imperative mood, with a type prefix:

```
feat: add sliding window prediction for PhoBERT
fix: stop suggested_labels from writing files on --help
docs: explain the storage layout
chore: update .gitignore
```

By contributing, you agree that your contribution is released under the [MIT License](LICENSE).
