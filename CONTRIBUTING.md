# Contributing

If you’ve found a bug or a spot where the docs could be clearer, you can open a pull request with a fix. If you’d like to show how you used the Landsat surface temperature composite in a city or region, see [Contribute a notebook](https://nlebovits.github.io/landsat-lst-pipeline/contribute/notebooks.html).

Everyone who participates in the project agrees to follow the [code of conduct](https://github.com/nlebovits/landsat-lst-pipeline/blob/main/CODE_OF_CONDUCT.md). If you find a security issue, use the private reporting process in the [security policy](https://github.com/nlebovits/landsat-lst-pipeline/blob/main/SECURITY.md).

## Discuss larger changes first

If you’re proposing a change that affects how people run the pipeline or interpret its results, open an issue before you start writing code. That includes adding a runtime dependency or changing how the pipeline calculates a value. In the issue, describe who needs the change and why. You can use the issue to talk through the approach with the maintainers before implementing it.

For a small fix, you can go straight to a pull request. Include enough context for a reviewer to understand the problem and see how your change addresses it.

## Set up your checkout

You’ll need Python 3.12, 3.13, or 3.14 and [uv](https://docs.astral.sh/uv/).

1. From the repository root, run `uv sync` to install the project and its development tools. If you’re working on the documentation site or running the Quarto check, use `uv sync --group docs` to install the site’s dependencies as well.
2. Install the Git hooks with [prek](https://prek.j178.dev/). The second command installs the hook that checks your commit messages with [Commitizen](https://commitizen-tools.github.io/commitizen/).

   ```bash
   prek install
   prek install --hook-type commit-msg
   ```

If your change touches `src/lst`, read [`AGENTS.md`](https://github.com/nlebovits/landsat-lst-pipeline/blob/main/AGENTS.md) before you start. It describes what belongs in each package layer, how the two engines fit into the pipeline, and how to label measurements.

## Make and review your change

Create a branch for your change. If you’re fixing a bug, add a test that reproduces it and passes with your fix. If you’re adding a feature, include a test that exercises the new behavior. Update any docs that readers will use to understand, run, or interpret the changed behavior.

Use [Conventional Commits](https://www.conventionalcommits.org/en/v1.0.0/) for each commit message. A message such as `fix(masks): count strict land in the coverage share` tells readers what changed and where. The release workflow uses these messages to choose the next version and write `CHANGELOG.md`.

Run the code yourself and check that it does what you say it does in the pull request. If you used a coding agent, review its changes and verify its results yourself. Be ready to explain any part of the change in review.

Before requesting review, take at least one pass through the diff specifically looking for ways the change could fail. Fix what you find and push those fixes to your branch.

## Run the checks

Run the same checks that CI runs. Start from the repository root and address any errors or warnings before you submit the change.

```bash
uv run ruff check .
uv run ty check \
  --extra-search-path tests \
  --extra-search-path fleet
uv run lint-imports --no-logo
uv run pytest
vale --minAlertLevel=error \
  README.md FINDINGS.md CONTRIBUTING.md docs/
uv run --group docs quarto render docs
python3 .github/scripts/check_links.py
python3 .github/scripts/check_links.py --site docs/_site
```

If Vale flags a passage, check the writing rules in [`docs/PROSE.md`](https://github.com/nlebovits/landsat-lst-pipeline/blob/main/docs/PROSE.md). If Quarto reruns a notebook while rendering the site, commit the updated outputs under `docs/_freeze/` with your change. CI uses those saved outputs to build the site. `README.md` is generated from the docs homepage, `docs/index.qmd`. After you change the homepage, run `python3 .github/scripts/build_readme.py` and commit both files.

## Open a pull request

Push your branch and open a pull request against `main`. In the template, explain what changed and how you tested it. If there’s an issue with more background, link to it so reviewers can follow the discussion.

The maintainers usually respond within a few days. If a week passes without a reply, one follow-up comment on the issue or pull request is enough. Keeping the discussion on GitHub gives everyone working on the change the same context.
